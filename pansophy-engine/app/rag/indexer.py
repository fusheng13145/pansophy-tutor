"""分块 → 嵌入 → 双索引灌入编排（T3.1 / T3.2 入库侧）。

本层只负责把解析产物编码为可检索记录并写入向量 / 关键词索引；解析分块在
:mod:`app.ingest.pipeline`，嵌入提供方在 :mod:`app.rag.embedding`。记录归属以
``course_id / chapter_id`` 限定检索范围，``meta`` 携带文档、章节与块序号用于溯源。
"""
from __future__ import annotations

from app.ingest.models import ParsedDocument
from app.rag.embedding import Embedder
from app.rag.keyword_index import KeywordIndex
from app.rag.models import EmbeddingRecord
from app.rag.vector_index import VectorIndex


def _record_id(doc_name: str, chunk_index: int) -> str:
    return f"doc:{doc_name}:chunk:{chunk_index}"


def build_records(
    doc: ParsedDocument,
    *,
    course_id: int | None = None,
    chapter_id: int | None = None,
    course_ref: str | None = None,
) -> list[EmbeddingRecord]:
    """由分块构造待灌入记录（向量先留空，嵌入后回填）。"""
    records: list[EmbeddingRecord] = []
    for chunk in doc.chunks:
        records.append(
            EmbeddingRecord(
                id=_record_id(doc.doc_name, chunk.index),
                text=chunk.content,
                course_id=course_id,
                chapter_id=chapter_id,
                vector=[],
                meta={
                    "doc": doc.doc_name,
                    "section": chunk.section or "",
                    "chunk_index": str(chunk.index),
                    "course_ref": course_ref or "",
                },
            )
        )
    return records


def index_chunks(
    doc: ParsedDocument,
    embedder: Embedder,
    keyword_index: KeywordIndex,
    vector_index: VectorIndex,
    *,
    course_id: int | None = None,
    chapter_id: int | None = None,
    course_ref: str | None = None,
) -> list[EmbeddingRecord]:
    """批量嵌入分块并灌入关键词 / 向量双索引，返回已落索引的记录。"""
    records = build_records(
        doc, course_id=course_id, chapter_id=chapter_id, course_ref=course_ref
    )
    if not records:
        return records

    vectors = embedder.embed_documents([record.text for record in records])
    for record, vector in zip(records, vectors):
        record.vector = vector

    keyword_index.upsert_many(records)
    vector_index.upsert_many(records)
    return records
