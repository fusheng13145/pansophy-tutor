"""文档入库编排（M7 前置）：解析分块 → 文本索引灌入 → 图谱候选抽取入库。

口径：
- 文本索引（分块 + 嵌入 + 向量 / 关键词双索引）是检索链路主路径，嵌入失败上抛，按不可用处理；
- 图谱抽取 / 入库为增强段：对话模型或图谱存储不可达时不阻断文本入库，整体标记 ``graph_degraded``；
- 抽取产物一律为候选状态，人工校验流转归 T2.4，本层不做状态审批。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from app.ingest.pipeline import parse_and_chunk
from app.kg.llm import LlmUnavailableError
from app.kg.repository import GraphStoreUnavailableError
from app.kg.service import GraphIngestionService, build_ingestion_service as build_graph_service
from app.rag.embedding import Embedder
from app.rag.index_store import (
    delete_document as delete_index_records,
    get_embedder,
    get_keyword_index,
    get_vector_index,
    persist_indexes,
)
from app.rag.indexer import index_chunks
from app.rag.keyword_index import KeywordIndex
from app.rag.vector_index import VectorIndex


@dataclass
class IngestResult:
    """一份文档的入库摘要：分块 / 灌入条数与图谱写入 / 降级状态。"""

    chunk_count: int
    indexed: int
    nodes_upserted: int = 0
    relations_upserted: int = 0
    graph_degraded: bool = False
    chunks: list[dict] = field(default_factory=list)

    @property
    def mode(self) -> str:
        return "DEGRADED" if self.graph_degraded else "FULL"


class IngestionService:
    """面向索引与图谱仓储协议注入的文档入库编排服务。"""

    def __init__(
        self,
        embedder: Embedder,
        keyword_index: KeywordIndex,
        vector_index: VectorIndex,
        graph_service: GraphIngestionService | None = None,
        *,
        snapshot_writer: Callable[[], int] | None = None,
    ) -> None:
        self._embedder = embedder
        self._keyword_index = keyword_index
        self._vector_index = vector_index
        self._graph_service = graph_service
        self._snapshot_writer = snapshot_writer

    def _persist(self) -> None:
        """入库成功后刷新快照；失败由快照层记录，不改变已完成的索引结果。"""
        if self._snapshot_writer is not None:
            self._snapshot_writer()

    def delete_document(self, doc_name: str, *, course_ref: str | None = None) -> dict:
        """删除文档的索引与图谱溯源，避免删除后仍被召回或残留节点。"""
        removed_records = delete_index_records(doc_name)
        removed_nodes = 0
        if self._graph_service is not None and course_ref:
            removed_nodes = self._graph_service.delete_document(course_ref, doc_name)
        return {"index_records": removed_records, "graph_nodes": removed_nodes}

    def ingest(
        self,
        doc_name: str,
        file_type: str,
        raw: bytes,
        *,
        course_ref: str | None = None,
        course_id: int | None = None,
        chapter_id: int | None = None,
        chapter_ref: str | None = None,
        graph_enabled: bool = True,
        graph_only: bool = False,
    ) -> IngestResult:
        """解析分块、灌入文本索引，并尽力抽取候选图谱；图谱段失败不阻断文本入库。

        ``graph_enabled=False`` 仅重建文本索引；``graph_only=True`` 仅抽取图谱、不写文本索引，
        供整本教材分章重抽，避免重复灌入。
        """
        doc = parse_and_chunk(doc_name, file_type, raw)
        if graph_only:
            result = IngestResult(chunk_count=len(doc.chunks), indexed=0)
            result.chunks = [
                {"index": chunk.index, "section": chunk.section, "content": chunk.content}
                for chunk in doc.chunks
            ]
            if self._graph_service is None:
                result.graph_degraded = True
                return result
            try:
                summary = self._graph_service.ingest_document(
                    doc, course_ref=course_ref, chapter_ref=chapter_ref
                )
                result.nodes_upserted = summary.nodes_upserted
                result.relations_upserted = summary.relations_upserted
            except (LlmUnavailableError, GraphStoreUnavailableError):
                result.graph_degraded = True
            return result

        records = index_chunks(
            doc,
            self._embedder,
            self._keyword_index,
            self._vector_index,
            course_id=course_id,
            chapter_id=chapter_id,
            course_ref=course_ref,
        )
        result = IngestResult(chunk_count=len(doc.chunks), indexed=len(records))
        result.chunks = [
            {"index": chunk.index, "section": chunk.section, "content": chunk.content}
            for chunk in doc.chunks
        ]
        self._persist()

        if not graph_enabled:
            result.graph_degraded = True
            return result

        if self._graph_service is None:
            result.graph_degraded = True
            return result

        try:
            summary = self._graph_service.ingest_document(
                doc, course_ref=course_ref, chapter_ref=chapter_ref
            )
            result.nodes_upserted = summary.nodes_upserted
            result.relations_upserted = summary.relations_upserted
        except (LlmUnavailableError, GraphStoreUnavailableError):
            # 图谱增强段不可达：文本检索链路仍可用，标注降级而非整体失败。
            result.graph_degraded = True
        return result


def build_ingestion_service() -> IngestionService:
    """按默认装配共享索引、嵌入器与图谱入库服务。"""
    return IngestionService(
        get_embedder(),
        get_keyword_index(),
        get_vector_index(),
        graph_service=build_graph_service(),
        snapshot_writer=persist_indexes,
    )
