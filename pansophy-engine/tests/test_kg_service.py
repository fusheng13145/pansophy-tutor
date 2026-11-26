"""T2.2 → T2.3 编排测试：抽取与入库串联、归属透传、异常上抛且不写库。"""
import pytest

from app.ingest.models import ParsedDocument, TextChunk
from app.kg.llm import LlmUnavailableError
from app.kg.repository import GraphStoreUnavailableError, WriteSummary
from app.kg.schema import KnowledgeGraph
from app.kg.service import GraphIngestionService


class _FakeExtractor:
    def __init__(self, graph: KnowledgeGraph, *, raise_exc: bool = False) -> None:
        self._graph = graph
        self._raise_exc = raise_exc
        self.calls: list[dict] = []

    def extract_document(self, doc, *, course_ref=None, chapter_ref=None):
        self.calls.append({"doc": doc, "course_ref": course_ref, "chapter_ref": chapter_ref})
        if self._raise_exc:
            raise LlmUnavailableError("对话模型不可用")
        return self._graph


class _FakeRepository:
    def __init__(self, summary: WriteSummary, *, raise_exc: bool = False) -> None:
        self._summary = summary
        self._raise_exc = raise_exc
        self.graphs: list[KnowledgeGraph] = []

    def upsert_graph(self, graph: KnowledgeGraph) -> WriteSummary:
        self.graphs.append(graph)
        if self._raise_exc:
            raise GraphStoreUnavailableError("图谱存储不可用")
        return self._summary

    def close(self) -> None:
        pass


def _doc() -> ParsedDocument:
    return ParsedDocument(
        doc_name="教材.pdf", file_type="pdf",
        chunks=[TextChunk(index=0, section="3.3", content="TCP 可靠传输", char_start=0, char_end=10)],
    )


def test_ingest_passes_refs_and_returns_summary():
    graph = KnowledgeGraph(course_ref="CS101")
    summary = WriteSummary(nodes_upserted=2, relations_upserted=1)
    extractor = _FakeExtractor(graph)
    repository = _FakeRepository(summary)

    result = GraphIngestionService(extractor, repository).ingest_document(
        _doc(), course_ref="CS101", chapter_ref="ch3"
    )

    assert result == summary
    assert extractor.calls[0]["course_ref"] == "CS101"
    assert extractor.calls[0]["chapter_ref"] == "ch3"
    assert repository.graphs == [graph]


def test_extractor_error_skips_repository():
    extractor = _FakeExtractor(KnowledgeGraph(), raise_exc=True)
    repository = _FakeRepository(WriteSummary(nodes_upserted=0, relations_upserted=0))

    with pytest.raises(LlmUnavailableError):
        GraphIngestionService(extractor, repository).ingest_document(_doc(), course_ref="CS101")

    assert repository.graphs == []


def test_repository_error_propagates():
    graph = KnowledgeGraph(course_ref="CS101")
    repository = _FakeRepository(WriteSummary(nodes_upserted=0, relations_upserted=0), raise_exc=True)

    with pytest.raises(GraphStoreUnavailableError):
        GraphIngestionService(_FakeExtractor(graph), repository).ingest_document(_doc())
