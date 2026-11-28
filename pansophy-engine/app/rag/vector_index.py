"""向量索引抽象（T3.1）：首版内存实现 + 余弦相似度，接口预留后续替换 FAISS。

索引与编码解耦：:class:`VectorIndex` 只负责向量存储与相似度召回；文本如何编码为向量
由 :class:`app.rag.embedding.Embedder` 完成。后续接入 FAISS 时保持本接口不变即可替换实现。
"""
from __future__ import annotations

import math
from typing import Protocol

from .models import EmbeddingRecord, SearchHit


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """余弦相似度；任一向量为零向量时返回 0.0。"""
    if len(a) != len(b):
        raise ValueError("向量维度不一致，无法计算相似度")
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _in_scope(record: EmbeddingRecord, course_id: int | None,
              chapter_id: int | None) -> bool:
    """课程 / 章节归属过滤；入参为 None 时不限制。"""
    if course_id is not None and record.course_id != course_id:
        return False
    if chapter_id is not None and record.chapter_id != chapter_id:
        return False
    return True


class VectorIndex(Protocol):
    """向量索引统一接口。"""

    def upsert(self, record: EmbeddingRecord) -> None:
        """写入或覆盖单条记录。"""

    def upsert_many(self, records: list[EmbeddingRecord]) -> None:
        """批量写入。"""

    def search(self, query_vector: list[float], k: int = 5,
               min_score: float | None = None,
               course_id: int | None = None,
               chapter_id: int | None = None) -> list[SearchHit]:
        """按相似度召回前 k 条；min_score 为可选相似度下限，course/chapter 限定归属范围。"""

    def rebuild(self, records: list[EmbeddingRecord]) -> None:
        """清空并以给定集合重建索引。"""

    def clear(self) -> None:
        """清空索引。"""

    def delete_by_doc(self, doc_name: str) -> int:
        """按文档名删除其全部记录，返回删除条数。"""

    def size(self) -> int:
        """当前记录数。"""

    def records(self) -> list[EmbeddingRecord]:
        """当前全部记录，供索引快照导出。"""


class InMemoryVectorIndex:
    """进程内内存向量索引：单进程演示与测试等价实现，可随时重建。"""

    def __init__(self) -> None:
        self._records: dict[str, EmbeddingRecord] = {}

    def upsert(self, record: EmbeddingRecord) -> None:
        self._records[record.id] = record

    def upsert_many(self, records: list[EmbeddingRecord]) -> None:
        for record in records:
            self.upsert(record)

    def search(self, query_vector: list[float], k: int = 5,
               min_score: float | None = None,
               course_id: int | None = None,
               chapter_id: int | None = None) -> list[SearchHit]:
        scored: list[SearchHit] = []
        for record in self._records.values():
            if not _in_scope(record, course_id, chapter_id):
                continue
            score = cosine_similarity(query_vector, record.vector)
            if min_score is not None and score < min_score:
                continue
            scored.append(SearchHit(record=record, score=score))
        scored.sort(key=lambda hit: hit.score, reverse=True)
        return scored[:k]

    def rebuild(self, records: list[EmbeddingRecord]) -> None:
        self.clear()
        self.upsert_many(records)

    def clear(self) -> None:
        self._records.clear()

    def delete_by_doc(self, doc_name: str) -> int:
        removed = [record_id for record_id, record in self._records.items()
                   if record.meta.get("doc") == doc_name]
        for record_id in removed:
            self._records.pop(record_id, None)
        return len(removed)

    def size(self) -> int:
        return len(self._records)

    def records(self) -> list[EmbeddingRecord]:
        """当前全部记录，供索引快照导出。"""
        return list(self._records.values())
