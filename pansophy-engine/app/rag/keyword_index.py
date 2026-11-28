"""关键词检索索引（T3.2）：BM25 精确匹配术语 / 协议名，与向量语义路互补。

首版基于 rank-bm25 的内存实现；中文走 jieba 分词，英文术语与数字原样保留。
索引与编码解耦：本模块只负责文本词项的 BM25 召回，向量编码由 Embedder 完成。
"""
from __future__ import annotations

import string
from typing import Protocol

import jieba
from rank_bm25 import BM25Okapi

from .models import EmbeddingRecord, SearchHit
from .vector_index import _in_scope

_PUNCTUATION = set(string.punctuation + "，。、；：？！“”‘’（）《》【】…—·")


def tokenize_keywords(text: str) -> list[str]:
    """中文 jieba 分词 + 英文/数字原样切分，过滤空白与标点，统一小写。"""
    tokens: list[str] = []
    for token in jieba.lcut(text.lower()):
        token = token.strip()
        if token and token not in _PUNCTUATION:
            tokens.append(token)
    return tokens


class KeywordIndex(Protocol):
    """关键词索引统一接口（与 VectorIndex 对齐的召回契约）。"""

    def upsert(self, record: EmbeddingRecord) -> None:
        """写入或覆盖单条记录。"""

    def upsert_many(self, records: list[EmbeddingRecord]) -> None:
        """批量写入。"""

    def search(self, query: str, k: int = 5,
               course_id: int | None = None,
               chapter_id: int | None = None) -> list[SearchHit]:
        """按 BM25 相关性召回前 k 条；course/chapter 限定归属范围。"""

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


class Bm25KeywordIndex:
    """基于 BM25Okapi 的内存关键词索引；语料变更后惰性重建。"""

    def __init__(self) -> None:
        self._records: dict[str, EmbeddingRecord] = {}
        self._tokens: dict[str, list[str]] = {}
        self._ordered_ids: list[str] = []
        self._bm25: BM25Okapi | None = None
        self._dirty = True

    def upsert(self, record: EmbeddingRecord) -> None:
        if record.id not in self._records:
            self._ordered_ids.append(record.id)
        self._records[record.id] = record
        self._tokens[record.id] = tokenize_keywords(record.text)
        self._dirty = True

    def upsert_many(self, records: list[EmbeddingRecord]) -> None:
        for record in records:
            self.upsert(record)

    def _rebuild(self) -> None:
        corpus = [self._tokens[record_id] for record_id in self._ordered_ids]
        self._bm25 = BM25Okapi(corpus) if corpus else None
        self._dirty = False

    def search(self, query: str, k: int = 5,
               course_id: int | None = None,
               chapter_id: int | None = None) -> list[SearchHit]:
        if not self._records:
            return []
        if self._dirty or self._bm25 is None:
            self._rebuild()
        query_tokens = tokenize_keywords(query)
        if not query_tokens:
            return []
        scores = self._bm25.get_scores(query_tokens)  # type: ignore[union-attr]

        hits: list[SearchHit] = []
        for index, record_id in enumerate(self._ordered_ids):
            record = self._records[record_id]
            if not _in_scope(record, course_id, chapter_id):
                continue
            hits.append(SearchHit(record=record, score=float(scores[index])))
        hits.sort(key=lambda hit: hit.score, reverse=True)
        return hits[:k]

    def rebuild(self, records: list[EmbeddingRecord]) -> None:
        self.clear()
        self.upsert_many(records)

    def clear(self) -> None:
        self._records.clear()
        self._tokens.clear()
        self._ordered_ids.clear()
        self._bm25 = None
        self._dirty = True

    def delete_by_doc(self, doc_name: str) -> int:
        removed = [record_id for record_id, record in self._records.items()
                   if record.meta.get("doc") == doc_name]
        for record_id in removed:
            self._records.pop(record_id, None)
            self._tokens.pop(record_id, None)
        if removed:
            self._ordered_ids = [record_id for record_id in self._ordered_ids
                                 if record_id in self._records]
            self._bm25 = None
            self._dirty = True
        return len(removed)

    def size(self) -> int:
        return len(self._records)

    def records(self) -> list[EmbeddingRecord]:
        """当前全部记录（按写入顺序），供索引快照导出。"""
        return [self._records[record_id] for record_id in self._ordered_ids]
