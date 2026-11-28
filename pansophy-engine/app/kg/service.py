"""图谱入库编排（T2.2 → T2.3）：解析文档 → 抽取候选 → 持久化到图谱存储。

本层只做编排，不重复抽取规则或存储细节：
- 抽取失败（对话模型不可用）直接上抛，不触发入库；
- 入库失败（图谱存储不可用）由仓储层抛 :class:`GraphStoreUnavailableError`；
- 两端均面向协议注入，便于替换实现与测试隔离。
"""
from __future__ import annotations

from app.ingest.models import ParsedDocument
from app.kg.extractor import KnowledgeExtractor, build_extractor
from app.kg.repository import GraphRepository, WriteSummary, build_repository


class GraphIngestionService:
    """单文档图谱入库编排：抽取候选节点 / 关系并写入图谱仓储。"""

    def __init__(self, extractor: KnowledgeExtractor, repository: GraphRepository) -> None:
        self._extractor = extractor
        self._repository = repository

    def ingest_document(
        self,
        doc: ParsedDocument,
        *,
        course_ref: str | None = None,
        chapter_ref: str | None = None,
    ) -> WriteSummary:
        """抽取文档候选图谱并入库，返回写入摘要。"""
        graph = self._extractor.extract_document(
            doc, course_ref=course_ref, chapter_ref=chapter_ref
        )
        return self._repository.upsert_graph(graph)

    def delete_document(self, course_ref: str, doc_name: str) -> int:
        """清理该文档在 Neo4j 的候选节点与关系；供文档删除级联调用。"""
        return self._repository.delete_by_document(course_ref, doc_name)


def build_ingestion_service() -> GraphIngestionService:
    """按默认装配抽取器与图谱仓储。"""
    return GraphIngestionService(build_extractor(), build_repository())
