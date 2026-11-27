"""评测集存取与结构校验（T7.2）。

数据集是评测的唯一事实来源：题目、参考答案要点与判分关键词都在这里冻结。
本模块只做读取、校验与分布统计，不触达模型、HTTP 或图谱存储。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Iterable, Sequence

DEFAULT_DATASET = Path(__file__).with_name("qa_dataset.jsonl")
REQUIRED_FIELDS = (
    "id", "course", "domain", "difficulty", "category", "question",
    "reference_answer", "keywords", "reference_status", "evidence_section",
)
CATEGORIES = ("knowledge", "refusal")
DOMAINS = ("体系结构", "物理层", "数据链路层", "网络层", "传输层", "应用层")
REFUSAL_DOMAIN = "课程外"


class DatasetError(ValueError):
    """评测集不符合约定结构。"""


def load_dataset(path: str | Path = DEFAULT_DATASET) -> list[dict]:
    rows: list[dict] = []
    seen: set[str] = set()
    with open(path, encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise DatasetError(f"第 {lineno} 行不是合法 JSON: {exc}") from exc
            missing = [key for key in REQUIRED_FIELDS if key not in row]
            if missing:
                raise DatasetError(f"第 {lineno} 行缺少字段: {', '.join(missing)}")
            qid = str(row["id"]).strip()
            if not qid:
                raise DatasetError(f"第 {lineno} 行 id 为空")
            if qid in seen:
                raise DatasetError(f"题目 id 重复: {qid}")
            seen.add(qid)

            if row["category"] not in CATEGORIES:
                raise DatasetError(f"{qid} 的 category 非法: {row['category']}")
            if row["difficulty"] not in ("easy", "medium", "hard"):
                raise DatasetError(f"{qid} 的 difficulty 非法: {row['difficulty']}")
            if row["reference_status"] not in ("verified", "pending"):
                raise DatasetError(f"{qid} 的 reference_status 非法: {row['reference_status']}")
            keywords = row["keywords"]
            if not isinstance(keywords, list) or not [k for k in keywords if str(k).strip()]:
                raise DatasetError(f"{qid} 的 keywords 必须为非空字符串列表")
            if row["category"] == "refusal" and row["domain"] != REFUSAL_DOMAIN:
                raise DatasetError(f"{qid} 为拒答题，domain 必须为「{REFUSAL_DOMAIN}」")
            rows.append(row)
    if not rows:
        raise DatasetError("评测集为空")
    return rows


def ready_questions(rows: Sequence[dict]) -> list[dict]:
    """返回可判分题目；存在未定稿题时整体拒绝，避免 pending 题混入指标。"""
    pending = [
        str(row["id"]) for row in rows
        if row["reference_status"] != "verified" or not str(row["reference_answer"]).strip()
    ]
    if pending:
        raise DatasetError(f"以下题目参考答案未定稿，不能用于评测: {', '.join(pending)}")
    return list(rows)


def dataset_digest(path: str | Path = DEFAULT_DATASET) -> str:
    """数据集指纹，供结果复现核对。"""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def distribution(rows: Sequence[dict]) -> dict:
    """按知识域、难度、题型统计题量，并给出与规划域集合的覆盖差异。"""
    domains: dict[str, int] = {}
    difficulties: dict[str, int] = {}
    categories: dict[str, int] = {}
    for row in rows:
        domains[row["domain"]] = domains.get(row["domain"], 0) + 1
        difficulties[row["difficulty"]] = difficulties.get(row["difficulty"], 0) + 1
        categories[row["category"]] = categories.get(row["category"], 0) + 1
    missing_domains = [domain for domain in DOMAINS if domain not in domains]
    return {
        "total": len(rows),
        "domains": domains,
        "difficulties": difficulties,
        "categories": categories,
        "missing_domains": missing_domains,
        "keywords_total": sum(len(row["keywords"]) for row in rows),
    }


def audit(rows: Sequence[dict]) -> list[str]:
    """数据面质量提示：域覆盖缺口、拒答样本缺失、难度失衡。"""
    stats = distribution(rows)
    warnings: list[str] = []
    if stats["missing_domains"]:
        warnings.append(f"知识域缺题: {', '.join(stats['missing_domains'])}")
    if stats["categories"].get("refusal", 0) == 0:
        warnings.append("缺少课程外拒答样本")
    if stats["difficulties"].get("hard", 0) < 2:
        warnings.append("hard 题少于 2 道，难度覆盖偏弱")
    return warnings


def iter_by_category(rows: Iterable[dict], category: str) -> list[dict]:
    return [row for row in rows if row["category"] == category]
