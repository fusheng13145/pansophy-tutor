"""候选重排（T6.2 改进后落地）：在 RRF 候选集上做可解释的词面重排。

蓝本二使用 Cross-Encoder（`ms-marco-MiniLM-L-6-v2`）对 10 个候选重排后取 3 条。本项目
不把 torch / sentence-transformers 作为首版硬依赖：中文课程场景下，术语覆盖率、章节
命中与 RRF 名次的轻量组合即可在 Top-5 上取得不低于原 RRF 的召回（见审计报告 A/B），
同时保持零模型加载、零额外延迟和可解释性。若后续需要神经重排，只需实现同一协议并
替换装配，不影响问答编排。
"""
from __future__ import annotations

import re

from app.rag.keyword_index import tokenize_keywords
from app.rag.models import SearchHit

_PUNCT = re.compile(r"[\s，。、；：！？“”‘’（）()\[\]{}.,;:!?/\\\-_]+")
_STOP_TERMS = {
    "的", "了", "是", "在", "有", "和", "与", "及", "对", "为", "中",
    "如何", "什么", "哪些", "怎么", "为什么", "请", "说明", "简述", "主要",
    "一个", "可以", "需要", "进行", "作用", "工作", "特点",
}


def _query_terms(query: str) -> set[str]:
    return {
        token for token in tokenize_keywords(query)
        if len(token) >= 2 and token not in _STOP_TERMS
    }


def _section_bonus(hit: SearchHit, terms: set[str]) -> float:
    section = _PUNCT.sub("", (hit.record.meta or {}).get("section", "")).lower()
    return 0.2 if section and any(term in section for term in terms) else 0.0


class LexicalReranker:
    """按“RRF 名次先验 + 查询术语覆盖 + 章节命中”重排候选。"""

    def __init__(self, *, top_k: int = 5, prior_weight: float = 0.35) -> None:
        self._top_k = top_k
        self._prior_weight = prior_weight

    def rerank(self, query: str, hits: list[SearchHit], *, top_k: int | None = None) -> list[SearchHit]:
        terms = _query_terms(query)
        limit = top_k or self._top_k
        if not hits:
            return []
        if not terms:
            return hits[:limit]

        def score(item: tuple[int, SearchHit]) -> float:
            rank, hit = item
            text_terms = _query_terms(hit.record.text)
            coverage = len(terms & text_terms) / len(terms)
            return (
                self._prior_weight / (rank + 1)
                + coverage
                + _section_bonus(hit, terms)
            )

        ranked = []
        for rank, hit in enumerate(hits):
            ranked.append((score((rank, hit)), hit))
        ranked.sort(key=lambda pair: pair[0], reverse=True)
        return [SearchHit(record=hit.record, score=item_score)
                for item_score, hit in ranked[:limit]]
