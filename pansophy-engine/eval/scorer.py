"""评测判分器（T7.2）：规则化关键词覆盖与召回 / 拒答 / 溯源信号。

口径对齐《评测方案与数据集规划》§2.2 / §2.3：
- `coverage`：参考答案要点关键词在生成答案中的覆盖率（要点完整度，客观近似分）；
- `recall_at_k`：参考答案关键词在 Top-k 召回片段中的覆盖率（检索召回信号，不计入答案正确率）；
- `refused`：答案是否诚实声明知识库未涵盖（低幻觉倾向信号，拒答不等于答案正确）；
- `traceable`：答案是否携带有效溯源条目。

全部为纯字符串函数，不触达模型、图谱或索引；关键词按归一化子串包含匹配。
"""
from __future__ import annotations

import re

_PUNCT = re.compile(r"[\s，。、；：！？“”‘’（）()\[\]{}.,;:!?/\\\-_]+")

# 保守拒答信号短语（归一化后子串匹配）；与"未找到依据"口径一致。
_REFUSAL_MARKERS = (
    "未找到相关依据",
    "未找到依据",
    "课程资料中未找到",
    "知识库中没有",
    "知识库未包含",
    "无法从课程资料",
    "未提供相关依据",
    "超出课程资料范围",
)


def _norm(text: str | None) -> str:
    """归一化：小写、去标点与空白，便于中文关键词子串包含匹配。"""
    if not text:
        return ""
    return _PUNCT.sub("", str(text).lower())


def _hit(keyword: str, haystack: str) -> bool:
    k = _norm(keyword)
    return bool(k) and k in haystack


def coverage(answer: str | None, keywords: list[str]) -> float:
    """答案要点关键词覆盖率 = 命中要点数 / 要点总数；无要点返回 0.0。"""
    if not keywords:
        return 0.0
    body = _norm(answer)
    hits = sum(1 for kw in keywords if _hit(kw, body))
    return hits / len(keywords)


def recall_at_k(chunks: list[str] | None, keywords: list[str]) -> float:
    """召回片段关键词覆盖率：任一 Top-k 片段命中即计入；无要点返回 0.0。"""
    if not keywords:
        return 0.0
    merged = _norm(" ".join(chunks or []))
    hits = sum(1 for kw in keywords if _hit(kw, merged))
    return hits / len(keywords)


def is_refused(answer: str | None) -> bool:
    """是否为保守拒答（诚实声明知识库未涵盖）；仅作低幻觉信号，不判定答案正确。"""
    body = _norm(answer)
    return any(_norm(marker) in body for marker in _REFUSAL_MARKERS)


def traceability_covered(sources: list[dict] | None) -> bool:
    """溯源是否有效：列表非空，且每条含来源标识（doc / source）。"""
    if not sources:
        return False
    for source in sources:
        if not isinstance(source, dict):
            if not str(source).strip():
                return False
            continue
        if not (source.get("doc") or source.get("source")):
            return False
    return True


def score_answer(
    answer: str | None,
    keywords: list[str],
    *,
    chunks: list[str] | None = None,
    sources: list[dict] | None = None,
) -> dict:
    """汇总单题判分结果。"""
    return {
        "coverage": round(coverage(answer, keywords), 4),
        "recall_at_k": round(recall_at_k(chunks, keywords), 4),
        "refused": is_refused(answer),
        "traceable": traceability_covered(sources),
    }
