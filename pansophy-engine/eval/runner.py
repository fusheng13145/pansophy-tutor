"""问答评测编排与结果汇总（T7.2）。

一条链路：数据集（`eval.dataset`）→ 逐题调用（可注入 ask 函数或 `eval.client.EngineQaClient`）
→ 判分（`eval.scorer`）→ 汇总与落盘。知识题按关键词覆盖判分，拒答题按“是否诚实拒答”判分，
两类分开统计，不把拒答计入知识题覆盖率。
"""
from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable, Sequence

from eval.client import EngineQaClient
from eval.dataset import DEFAULT_DATASET, dataset_digest, distribution, load_dataset, ready_questions
from eval.scorer import is_refused, score_answer, traceability_covered

ANSWER_FN = Callable[[str], dict]


def evaluate(questions: Sequence[dict], ask: ANSWER_FN, *, top_k: int = 5) -> list[dict]:
    """逐题调用并判分；单题失败记录错误，不中断整批。"""
    rows: list[dict] = []
    for question in questions:
        qid = str(question["id"])
        started = time.perf_counter()
        try:
            payload = ask(str(question["question"]))
        except Exception as exc:  # noqa: BLE001 - 单题故障落记录后继续
            rows.append({
                "id": qid,
                "category": question["category"],
                "domain": question["domain"],
                "difficulty": question["difficulty"],
                "error_type": type(exc).__name__,
                "error": str(exc)[:300],
                "latency_ms": round((time.perf_counter() - started) * 1000),
            })
            continue

        answer = payload.get("answer") or ""
        hits = payload.get("hits") or []
        sources = payload.get("sources") or []
        base = {
            "id": qid,
            "category": question["category"],
            "domain": question["domain"],
            "difficulty": question["difficulty"],
            "question": question["question"],
            "answer": answer,
            "refused": is_refused(answer),
            "traceable": traceability_covered(sources),
            "hits_count": len(hits),
            "sources_count": len(sources),
            "mode": payload.get("mode") or "",
            "model": payload.get("model") or "",
            "latency_ms": round((time.perf_counter() - started) * 1000),
        }

        if question["category"] == "refusal":
            # 拒答题不存在参考答案覆盖度；答对即“诚实拒答”。
            base.update({"coverage": None, "recall_at_k": None, "correct": base["refused"]})
        else:
            metrics = score_answer(
                answer,
                list(question["keywords"]),
                chunks=[str(hit.get("text") or "") for hit in hits[:top_k]],
                sources=sources,
            )
            base.update({
                "coverage": metrics["coverage"],
                "recall_at_k": metrics["recall_at_k"],
                "correct": None,
            })
        rows.append(base)
    return rows


def _mean(values: Iterable[float]) -> float | None:
    items = [float(value) for value in values]
    return round(sum(items) / len(items), 4) if items else None


def summarize(rows: Sequence[dict]) -> dict:
    """汇总知识题与拒答题指标；错误行单列，不计入任何分母。"""
    answered = [row for row in rows if "error" not in row]
    knowledge = [row for row in answered if row["category"] == "knowledge"]
    refusals = [row for row in answered if row["category"] == "refusal"]

    by_domain: dict[str, dict] = {}
    for row in rows:
        domain = str(row.get("domain") or "未分类")
        bucket = by_domain.setdefault(domain, {"total": 0, "answered": 0, "coverage": []})
        bucket["total"] += 1
        if "error" not in row:
            bucket["answered"] += 1
            if row.get("coverage") is not None:
                bucket["coverage"].append(row["coverage"])

    return {
        "total": len(rows),
        "answered": len(answered),
        "errors": len(rows) - len(answered),
        "knowledge": len(knowledge),
        "refusal": len(refusals),
        "coverage": _mean(row["coverage"] for row in knowledge),
        "recall_at_k": _mean(row["recall_at_k"] for row in knowledge),
        "refused_rate": _mean(1.0 if row["refused"] else 0.0 for row in answered),
        "refusal_accuracy": _mean(1.0 if row["correct"] else 0.0 for row in refusals),
        "traceable_rate": _mean(1.0 if row["traceable"] else 0.0 for row in answered),
        "avg_latency_ms": _mean(row["latency_ms"] for row in answered),
        "by_domain": {
            domain: {
                "total": bucket["total"],
                "answered": bucket["answered"],
                "coverage": _mean(bucket["coverage"]),
            }
            for domain, bucket in by_domain.items()
        },
        "caveat": (
            "coverage 是知识题参考答案关键词覆盖的客观近似，不等同人工判定的答案正确率；"
            "拒答正确率仅衡量课程外问题是否被诚实拒绝；指标为待验证目标，取得实测前不宣称达标。"
        ),
    }


def run(
    *,
    dataset_path: str | Path = DEFAULT_DATASET,
    base_url: str = "http://127.0.0.1:8001",
    course_id: int | None = None,
    course_ref: str | None = None,
    top_k: int = 5,
    timeout: float = 120.0,
    ids: Sequence[str] | None = None,
    tag: str = "run",
    notes: str = "",
) -> dict:
    rows = ready_questions(load_dataset(dataset_path))
    questions = [row for row in rows if not ids or str(row["id"]) in set(ids)]
    if not questions:
        raise ValueError("过滤后没有可评测题目")

    client = EngineQaClient(base_url, course_id=course_id, course_ref=course_ref, timeout=timeout)
    started_at = datetime.now().isoformat(timespec="seconds")
    started = time.perf_counter()
    results = evaluate(questions, client, top_k=top_k)
    return {
        "meta": {
            "tag": tag,
            "notes": notes,
            "dataset": str(dataset_path),
            "dataset_sha256_16": dataset_digest(dataset_path),
            "distribution": distribution(questions),
            "base_url": client.base_url,
            "course_id": course_id,
            "course_ref": course_ref,
            "top_k": top_k,
            "started_at": started_at,
            "elapsed_sec": round(time.perf_counter() - started, 1),
        },
        "summary": summarize(results),
        "results": results,
    }


def write_json(document: dict, path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def write_report(documents: Sequence[dict], path: str | Path) -> Path:
    """多轮结果合并为 Markdown 报告：总表 + 分域表 + 口径说明。"""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# T7.2 问答评测报告",
        "",
        f"> 生成时间：{datetime.now().isoformat(timespec='seconds')} ｜ 数据集："
        f"{documents[0]['meta']['dataset'] if documents else '-'}",
        "",
        "## 汇总",
        "",
        "| 批次 | 题数 | 知识题 | 拒答题 | 覆盖率 | Recall@k | 拒答率 | 拒答正确率 | 溯源覆盖 | 错误 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for document in documents:
        meta, summary = document["meta"], document["summary"]
        lines.append(
            f"| {meta.get('tag', '-')} | {summary['total']} | {summary['knowledge']} "
            f"| {summary['refusal']} | {summary['coverage']} | {summary['recall_at_k']} "
            f"| {summary['refused_rate']} | {summary['refusal_accuracy']} "
            f"| {summary['traceable_rate']} | {summary['errors']} |"
        )

    lines += ["", "## 分域覆盖（知识题）", "", "| 批次 | 知识域 | 题数 | 覆盖率 |", "| --- | --- | --- | --- |"]
    for document in documents:
        for domain, item in document["summary"]["by_domain"].items():
            if item["coverage"] is None:
                continue
            lines.append(
                f"| {document['meta'].get('tag', '-')} | {domain} | {item['answered']} | {item['coverage']} |"
            )

    lines += [
        "",
        "## 口径说明",
        "",
        "- **覆盖率**：知识题参考答案关键词在生成答案中的命中比例，是答案要点完整度的客观近似；",
        "- **Recall@k**：知识题关键词在 Top-k 召回片段中的命中比例，只作检索信号，不计入答案正确率；",
        "- **拒答率 / 拒答正确率**：前者统计全部答案中声明“未找到相关依据”的比例，后者只统计课程外拒答题，"
        "衡量是否按预期拒答；两者都不等于知识题答对率；",
        "- **溯源覆盖**：答案携带来源条目且每条含 `doc` / `source` 标识的比例；",
        "- 规则化命中不等同人工正确判定；语义级判定（LLM-as-judge）为后置项，接入前不填该列。",
    ]
    out.write_text("\n".join(lines), encoding="utf-8")
    return out
