"""图谱标注候选处理、分层抽样与一致率统计（T7.3）。

与 `eval/kg_annotation_guide.md` 一一对应：候选去重 → 域×粒度分层配额抽样 →
生成批次 CSV → 回填后按三人多数票统计准确率、Wilson 区间与 Fleiss κ 一致性。
纯标准库，不触达 Neo4j 或模型。

样本编号 `KG-N-###` / `KG-R-###` 与列结构由 `kg_annotation_template.csv` 冻结。
"""
from __future__ import annotations

import csv
import json
import math
import random
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Callable, Iterable, Sequence

HEADER = [
    "sample_id", "domain", "level", "node_id", "name", "definition", "chapter",
    "annotator_a", "annotator_b", "annotator_c",
    "relation_type", "relation_source", "relation_target",
    "evidence_note", "disagreement",
]

DOMAIN_QUOTAS = {
    "体系结构": 24,
    "物理层": 24,
    "数据链路层": 32,
    "网络层": 48,
    "传输层": 40,
    "应用层": 32,
}
LEVEL_WEIGHTS = {1: 3, 2: 4, 3: 3}
RELATION_TYPE_QUOTAS = {"CONTAINS": 45, "PRECEDES": 25, "SIBLING": 10, "RELATED": 10}
RELATION_TYPES = set(RELATION_TYPE_QUOTAS)
LABELS = ("✓", "△", "✗")

_PUNCT = re.compile(r"[\s，。、；：！？“”‘’（）()\[\]{}.,;:!?/\\\-_]+")
_BRACKET = re.compile(r"[（(]([^）)]*)[）)]")
_THREE = re.compile(r"\d+\.\d+\.\d+")
_TWO = re.compile(r"\d+\.\d+")


def normalize_name(name: str | None) -> str:
    """全角转半角、小写、去空白与标点，用于同名判定。"""
    if not name:
        return ""
    return _PUNCT.sub("", unicodedata.normalize("NFKC", str(name)).lower())


def extract_aliases(definition: str | None) -> set[str]:
    """取定义中首个括号内的别名，过滤单字与纯数字。"""
    if not definition:
        return set()
    match = _BRACKET.search(str(definition))
    if not match:
        return set()
    raw = re.split(r"[、,，/／|]", match.group(1))
    return {
        normalize_name(item) for item in raw
        if len(normalize_name(item)) >= 2 and not normalize_name(item).isdigit()
    }


def infer_level(chapter: str | None) -> int:
    """由章节编号推断粒度：章=1、节=2、知识点=3。"""
    text = str(chapter or "")
    if _THREE.search(text):
        return 3
    if _TWO.search(text):
        return 2
    return 1


def load_candidates(path: str | Path) -> list[dict]:
    """读取候选 JSONL，按 kind 校验必需字段。"""
    rows: list[dict] = []
    with open(path, encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            if not line.strip():
                continue
            record = json.loads(line)
            kind = record.get("kind")
            if kind not in ("node", "relation"):
                raise ValueError(f"第 {lineno} 行 kind 必须为 node/relation")
            required = (
                ("node_id", "name", "chapter") if kind == "node"
                else ("relation_type", "relation_source", "relation_target")
            )
            missing = [key for key in required if not str(record.get(key) or "").strip()]
            if missing:
                raise ValueError(f"第 {lineno} 行缺少字段: {', '.join(missing)}")
            if not str(record.get("domain") or "").strip():
                raise ValueError(f"第 {lineno} 行缺少 domain")
            if kind == "relation" and record["relation_type"] not in RELATION_TYPES:
                raise ValueError(f"第 {lineno} 行 relation_type 非法: {record['relation_type']}")
            rows.append(record)
    if not rows:
        raise ValueError("候选集为空")
    return rows


def mark_duplicates(nodes: Sequence[dict]) -> tuple[list[dict], int]:
    """同名，或“名称/别名”与已保留条目互为名称/别名时判重，保留原条目供标注。"""
    pool: list[dict] = []
    seen: list[tuple[str, set[str], str]] = []
    duplicates = 0
    for node in nodes:
        name = normalize_name(node.get("name"))
        aliases = extract_aliases(node.get("definition"))
        original_id: str | None = None
        for kept_name, kept_aliases, kept_id in seen:
            if not name:
                continue
            if name == kept_name or name in kept_aliases or (aliases & {kept_name}):
                original_id = kept_id
                break
        enriched = dict(node)
        if original_id is not None:
            enriched["duplicate_of"] = original_id
            duplicates += 1
        else:
            seen.append((name, aliases, str(node["node_id"])))
        pool.append(enriched)
    return pool, duplicates


def _allocate(sizes: dict[str, int], total: int, weights: dict[str, int]) -> dict[str, int]:
    """按权重比例分配名额并受候选量上限约束；缺口在有余量的层间按比例再分。"""
    take = {name: 0 for name in sizes}
    remaining = min(total, sum(sizes.values()))
    while remaining > 0:
        candidates = [name for name in sizes if take[name] < sizes[name]]
        if not candidates:
            break
        weight_total = sum(max(weights.get(name, 1), 1) for name in candidates)
        shares = {
            name: remaining * max(weights.get(name, 1), 1) / weight_total
            for name in candidates
        }
        granted = 0
        for name in sorted(candidates, key=lambda item: (-shares[item], item)):
            room = sizes[name] - take[name]
            add = min(int(shares[name]), room)
            if add:
                take[name] += add
                granted += add
        if granted == 0:
            name = min(candidates, key=lambda item: (-shares[item], item))
            take[name] += 1
            granted = 1
        remaining -= granted
    return take


def _sample_group(
    group: Sequence[dict], count: int, rng: random.Random,
    key_fn: Callable[[dict], str], weights: dict[str, int],
) -> list[dict]:
    """组内再按 key 分层抽样，保证层级/类型比例。"""
    strata: dict[str, list[dict]] = {}
    for item in group:
        strata.setdefault(key_fn(item), []).append(item)
    sizes = {name: len(items) for name, items in strata.items()}
    take = _allocate(sizes, count, weights)
    selected: list[dict] = []
    for name, items in strata.items():
        if take.get(name):
            selected.extend(rng.sample(items, take[name]))
    return selected


def stratified_sample(
    items: Sequence[dict], total: int, weights: dict[str, int], *,
    seed: int, key_fn: Callable[[dict], str], inner_key_fn: Callable[[dict], str] | None = None,
    inner_weights: dict[str, int] | None = None,
) -> list[dict]:
    """两层分层抽样：先按 key_fn 分配总量，再按 inner_key_fn 分配组内名额。"""
    groups: dict[str, list[dict]] = {}
    for item in items:
        groups.setdefault(str(key_fn(item)), []).append(item)
    sizes = {name: len(group) for name, group in groups.items()}
    take = _allocate(sizes, min(total, len(items)), weights)
    rng = random.Random(seed)
    selected: list[dict] = []
    for name, group in groups.items():
        count = take.get(name, 0)
        if not count:
            continue
        if inner_key_fn and inner_weights:
            selected.extend(_sample_group(group, count, rng, inner_key_fn, inner_weights))
        else:
            selected.extend(rng.sample(group, count))
    return selected


def build_batch(
    candidates: Sequence[dict],
    *,
    node_total: int = 200,
    relation_total: int = 90,
    seed: int = 20261127,
) -> tuple[list[dict], dict]:
    """生成标注批次行与批次摘要。"""
    nodes = [item for item in candidates if item["kind"] == "node"]
    relations = [item for item in candidates if item["kind"] == "relation"]
    pool, duplicate_count = mark_duplicates(nodes)
    for node in pool:
        node["level"] = infer_level(node.get("chapter"))

    selected_nodes = stratified_sample(
        pool, node_total, DOMAIN_QUOTAS, seed=seed,
        key_fn=lambda item: item["domain"],
        inner_key_fn=lambda item: str(item["level"]),
        inner_weights={str(key): value for key, value in LEVEL_WEIGHTS.items()},
    )
    selected_relations = stratified_sample(
        relations, relation_total, RELATION_TYPE_QUOTAS, seed=seed,
        key_fn=lambda item: item["relation_type"],
    )

    rows: list[dict] = []
    for index, node in enumerate(selected_nodes, 1):
        note = (
            f"疑似重复（与 {node['duplicate_of']} 同名或别名相交）"
            if node.get("duplicate_of") else ""
        )
        rows.append({
            "sample_id": f"KG-N-{index:03d}",
            "domain": node["domain"],
            "level": node["level"],
            "node_id": node["node_id"],
            "name": node["name"],
            "definition": str(node.get("definition") or "")[:120],
            "chapter": node["chapter"],
            "annotator_a": "", "annotator_b": "", "annotator_c": "",
            "relation_type": "", "relation_source": "", "relation_target": "",
            "evidence_note": "",
            "disagreement": note,
        })
    for index, relation in enumerate(selected_relations, 1):
        rows.append({
            "sample_id": f"KG-R-{index:03d}",
            "domain": relation["domain"],
            "level": "",
            "node_id": "", "name": "", "definition": "", "chapter": "",
            "annotator_a": "", "annotator_b": "", "annotator_c": "",
            "relation_type": relation["relation_type"],
            "relation_source": relation["relation_source"],
            "relation_target": relation["relation_target"],
            "evidence_note": str(relation.get("evidence_note") or ""),
            "disagreement": "",
        })

    node_domains = Counter(row["domain"] for row in rows if row["sample_id"].startswith("KG-N"))
    node_levels = Counter(row["level"] for row in rows if row["sample_id"].startswith("KG-N"))
    relation_types = Counter(row["relation_type"] for row in rows if row["sample_id"].startswith("KG-R"))
    summary = {
        "candidates_nodes": len(nodes),
        "candidates_relations": len(relations),
        "unique_nodes": len(nodes) - duplicate_count,
        "duplicates": duplicate_count,
        "sampled_nodes": len(selected_nodes),
        "sampled_relations": len(selected_relations),
        "node_domain_dist": dict(node_domains),
        "node_level_dist": dict(node_levels),
        "relation_type_dist": dict(relation_types),
        "seed": seed,
        "node_total": node_total,
        "relation_total": relation_total,
        "node_shortfall": node_total - len(selected_nodes),
        "relation_shortfall": relation_total - len(selected_relations),
    }
    return rows, summary


def write_batch(rows: Sequence[dict], path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=HEADER)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in HEADER})
    return out


def read_annotations(path: str | Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise ValueError("标注表为空")
    missing = [key for key in HEADER if key not in (rows[0] or {})]
    if missing:
        raise ValueError(f"标注表缺少列: {', '.join(missing)}")
    return rows


def majority(labels: Sequence[str]) -> tuple[str | None, Counter]:
    """三票多数票；无 ≥2 票一致时返回 None（进入仲裁）。"""
    votes = Counter(label for label in labels if label in LABELS)
    if not votes:
        return None, votes
    label, count = votes.most_common(1)[0]
    return (label if count >= 2 else None), votes


def fleiss_kappa(label_rows: Sequence[Sequence[str]]) -> float | None:
    """Fleiss' κ：三名标注者的类别一致性（扣除随机一致后的实际一致度）。"""
    rows = [list(labels) for labels in label_rows if len(labels) == 3]
    total = len(rows)
    if total == 0:
        return None
    categories = list(LABELS)
    p_i = []
    category_totals = Counter()
    for labels in rows:
        counts = Counter(labels)
        for label, count in counts.items():
            category_totals[label] += count
        p_i.append(sum(count * (count - 1) for count in counts.values()) / (3 * 2))
    p_bar = sum(p_i) / total
    p_e = sum((category_totals[label] / (total * 3)) ** 2 for label in categories)
    if p_e >= 1:
        # 全部标注同档时随机一致度为 1，κ 无定义；全票一致按 1.0 报告并注明口径。
        return 1.0 if p_bar >= 1 else None
    return round((p_bar - p_e) / (1 - p_e), 4)


def wilson_interval(success: int, total: int, *, z: float = 1.96) -> tuple[float | None, float | None]:
    """Wilson 95% 置信区间。"""
    if total <= 0:
        return None, None
    p = success / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    margin = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return round(max(0.0, center - margin), 4), round(min(1.0, center + margin), 4)


def annotation_stats(rows: Sequence[dict]) -> dict:
    """知识点/关系分别统计：多数票 ✓ 记为正确，△/✗/无多数均不计正确。"""
    buckets: dict[str, list[dict]] = {"node": [], "relation": []}
    label_rows: dict[str, list[list[str]]] = {"node": [], "relation": []}
    incomplete: list[str] = []
    invalid: list[str] = []

    for row in rows:
        sample_id = str(row.get("sample_id") or "")
        kind = "relation" if sample_id.startswith("KG-R") else "node"
        labels = [str(row.get(key) or "").strip() for key in ("annotator_a", "annotator_b", "annotator_c")]
        labels = [label for label in labels if label]
        if len(labels) != 3:
            incomplete.append(sample_id)
            continue
        if any(label not in LABELS for label in labels):
            invalid.append(sample_id)
            continue
        label, _ = majority(labels)
        buckets[kind].append({
            "sample_id": sample_id,
            "domain": row.get("domain") or "未分类",
            "majority": label,
            "correct": label == "✓",
        })
        label_rows[kind].append(labels)

    def summarize(items: Sequence[dict], labels: Sequence[Sequence[str]]) -> dict:
        total = len(items)
        correct = sum(1 for item in items if item["correct"])
        low, high = wilson_interval(correct, total)
        by_domain: dict[str, list[dict]] = {}
        for item in items:
            by_domain.setdefault(item["domain"], []).append(item)
        return {
            "total": total,
            "correct": correct,
            "accuracy": round(correct / total, 4) if total else None,
            "ci95": [low, high],
            "kappa": fleiss_kappa(labels),
            "no_majority": [item["sample_id"] for item in items if item["majority"] is None],
            "wrong": [item["sample_id"] for item in items if item["majority"] in ("△", "✗")],
            "by_domain": {
                domain: {
                    "total": len(group),
                    "correct": sum(1 for item in group if item["correct"]),
                }
                for domain, group in by_domain.items()
            },
        }

    return {
        "rows": len(rows),
        "complete": len(buckets["node"]) + len(buckets["relation"]),
        "incomplete": incomplete,
        "invalid_labels": invalid,
        "node": summarize(buckets["node"], label_rows["node"]),
        "relation": summarize(buckets["relation"], label_rows["relation"]),
        "caveat": "△ 不计为正确；无多数条目经第四人仲裁后方可计入结论；κ 仅反映一致度，不替代准确率。",
    }
