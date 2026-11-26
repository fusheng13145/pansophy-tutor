"""混合检索编排（T3.2）：关键词 BM25 路 + 向量路并行召回，RRF 融合去重。

RRF（Reciprocal Rank Fusion）只依赖各路排名、不依赖分数量纲，避免 BM25 原始分与
余弦分尺度不一致导致的加权偏差；两路权重与 RRF 常数均可配置。
"""
from __future__ import annotations

from app.config import Settings

from .embedding import Embedder
from .keyword_index import KeywordIndex
from .models import EmbeddingRecord, SearchHit
from .vector_index import VectorIndex


def rrf_fuse(
    keyword_hits: list[SearchHit],
    vector_hits: list[SearchHit],
    *,
    rrf_k: int = 60,
    keyword_weight: float = 0.4,
    vector_weight: float = 0.6,
    top_k: int = 5,
) -> list[SearchHit]:
    """倒数排名融合：同记录命中多路时累加 RRF 分数，按融合分降序取前 top_k。"""
    scores: dict[str, float] = {}
    records: dict[str, EmbeddingRecord] = {}

    def accumulate(hits: list[SearchHit], weight: float) -> None:
        for rank, hit in enumerate(hits, start=1):
            records[hit.record.id] = hit.record
            scores[hit.record.id] = scores.get(hit.record.id, 0.0) + weight / (rrf_k + rank)

    accumulate(keyword_hits, keyword_weight)
    accumulate(vector_hits, vector_weight)

    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    return [SearchHit(record=records[record_id], score=score)
            for record_id, score in ranked[:top_k]]


class HybridRetriever:
    """混合检索服务：编排关键词路与向量路召回，输出融合后的候选文本块。"""

    def __init__(
        self,
        embedder: Embedder,
        keyword_index: KeywordIndex,
        vector_index: VectorIndex,
        *,
        retrieval_top_k: int,
        keyword_top_k: int,
        vector_top_k: int,
        rrf_k: int,
        keyword_weight: float,
        vector_weight: float,
        min_score: float | None = None,
    ) -> None:
        self._embedder = embedder
        self._keyword_index = keyword_index
        self._vector_index = vector_index
        self._retrieval_top_k = retrieval_top_k
        self._keyword_top_k = keyword_top_k
        self._vector_top_k = vector_top_k
        self._rrf_k = rrf_k
        self._keyword_weight = keyword_weight
        self._vector_weight = vector_weight
        self._min_score = min_score

    @classmethod
    def from_settings(cls, embedder: Embedder, keyword_index: KeywordIndex,
                      vector_index: VectorIndex, settings: Settings) -> "HybridRetriever":
        return cls(
            embedder,
            keyword_index,
            vector_index,
            retrieval_top_k=settings.retrieval_top_k,
            keyword_top_k=settings.keyword_top_k,
            vector_top_k=settings.vector_top_k,
            rrf_k=settings.rrf_k,
            keyword_weight=settings.keyword_weight,
            vector_weight=settings.vector_weight,
            min_score=settings.embedding_min_score,
        )

    def retrieve(self, query: str, *, k: int | None = None,
                 course_id: int | None = None,
                 chapter_id: int | None = None) -> list[SearchHit]:
        """并行召回两路并融合；course/chapter 限定检索语料归属范围。"""
        query_vector = self._embedder.embed_query(query)
        vector_hits = self._vector_index.search(
            query_vector,
            k=self._vector_top_k,
            min_score=self._min_score,
            course_id=course_id,
            chapter_id=chapter_id,
        )
        keyword_hits = self._keyword_index.search(
            query,
            k=self._keyword_top_k,
            course_id=course_id,
            chapter_id=chapter_id,
        )
        return rrf_fuse(
            keyword_hits,
            vector_hits,
            rrf_k=self._rrf_k,
            keyword_weight=self._keyword_weight,
            vector_weight=self._vector_weight,
            top_k=k or self._retrieval_top_k,
        )
