"""T2.2 知识点抽取测试：实体/关系映射、JSON 兜底解析、清洗去重、粒度回退与失败语义。"""
import pytest

from app.ingest.models import ParsedDocument, TextChunk
from app.kg.extractor import KnowledgeExtractor
from app.kg.llm import LlmUnavailableError
from app.kg.schema import NodeStatus, RelationType


class _FakeLlm:
    """记录调用次数，按序返回预设文本；可配置抛出不可用异常。"""

    provider = "fake"

    def __init__(self, responses: str | list[str], *, raise_exc: bool = False) -> None:
        self._responses = responses if isinstance(responses, list) else [responses]
        self._raise_exc = raise_exc
        self.calls: list[list[dict]] = []

    def chat(self, messages, *, temperature=None, max_tokens=None):
        self.calls.append(messages)
        if self._raise_exc:
            raise LlmUnavailableError("模拟对话模型不可用")
        return self._responses[min(len(self.calls) - 1, len(self._responses) - 1)]


def _chunk(index: int, section: str | None, content: str) -> TextChunk:
    return TextChunk(index=index, section=section, content=content,
                     char_start=0, char_end=len(content))


def _doc(chunks: list[TextChunk]) -> ParsedDocument:
    return ParsedDocument(doc_name="教材.pdf", file_type="pdf", chunks=chunks)


def test_concepts_and_triples_mapped_with_provenance():
    payload = (
        '{"concepts": [{"name": "TCP协议", "definition": "面向连接的可靠传输协议", '
        '"aliases": ["传输控制协议"]}], '
        '"triples": [["传输层", "依赖", "TCP协议"]]}'
    )
    llm = _FakeLlm(payload)
    extractor = KnowledgeExtractor(llm)

    graph = extractor.extract_document(
        _doc([_chunk(3, "3.3 传输层", "TCP 提供可靠的端到端传输。")]),
        course_ref="CS101", chapter_ref="ch3",
    )

    assert len(graph.nodes) == 1
    node = graph.nodes[0]
    assert node.name == "TCP协议"
    assert node.definition == "面向连接的可靠传输协议"
    assert node.aliases == ["传输控制协议"]
    assert node.chapter == "3.3 传输层"
    assert node.status == NodeStatus.CANDIDATE
    assert node.course_ref == "CS101"
    assert node.chapter_ref == "ch3"
    assert node.provenance.doc == "教材.pdf"
    assert node.provenance.chunk_index == 3
    assert node.provenance.evidence

    assert len(graph.relations) == 1
    rel = graph.relations[0]
    assert rel.source == "传输层"
    assert rel.target == "TCP协议"
    assert rel.type == RelationType.PRECEDES
    assert rel.raw_label == "依赖"
    assert rel.provenance.section == "3.3 传输层"


def test_code_block_payload_falls_back_to_regex():
    payload = '```json\n{"concepts": [{"name": "IP协议", "definition": "网络层寻址协议"}], "triples": []}\n```'
    llm = _FakeLlm(payload)

    graph = KnowledgeExtractor(llm).extract_document(_doc([_chunk(1, "3.2 网络层", "IP 负责寻址。")]))

    assert [n.name for n in graph.nodes] == ["IP协议"]


def test_invalid_entities_are_filtered():
    payload = (
        '{"concepts": ['
        '{"name": "内容"}, {"name": ""}, {"name": "' + "x" * 21 + '"}, '
        '{"name": "TCP协议", "definition": "可靠传输"}], '
        '"triples": [["", "依赖", "TCP协议"], ["TCP协议", "相关", "目录"]]}'
    )
    llm = _FakeLlm(payload)

    graph = KnowledgeExtractor(llm).extract_document(_doc([_chunk(1, "3.3", "TCP 可靠传输。")]))

    assert [n.name for n in graph.nodes] == ["TCP协议"]
    assert graph.relations == []


def test_dedupe_nodes_and_merge_aliases_and_definitions():
    first = '{"concepts": [{"name": "IP协议", "aliases": ["网际协议"]}], "triples": [["网络层", "包含", "IP协议"]]}'
    second = '{"concepts": [{"name": "IP协议", "definition": "寻址协议", "aliases": ["网际协议"]}], "triples": [["网络层", "包含", "IP协议"]]}'
    llm = _FakeLlm([first, second])

    graph = KnowledgeExtractor(llm).extract_document(
        _doc([_chunk(1, "3.2", "IP 寻址。"), _chunk(2, "3.2 续", "IP 协议续。")])
    )

    assert len(graph.nodes) == 1
    node = graph.nodes[0]
    assert node.definition == "寻址协议"
    assert node.aliases == ["网际协议"]
    assert len(graph.relations) == 1


def test_short_section_is_extracted_in_one_call():
    llm = _FakeLlm('{"concepts": [], "triples": []}')
    chunks = [_chunk(1, "3.2", "网络层负责寻址。"), _chunk(2, "3.2", "路由转发相关。")]

    KnowledgeExtractor(llm, max_chars=50).extract_document(_doc(chunks))

    assert len(llm.calls) == 1


def test_oversized_section_falls_back_to_chunk_calls():
    llm = _FakeLlm('{"concepts": [], "triples": []}')
    chunks = [_chunk(1, "3.2", "字" * 60), _chunk(2, "3.2", "句" * 60)]

    KnowledgeExtractor(llm, max_chars=50).extract_document(_doc(chunks))

    assert len(llm.calls) == 2


def test_oversized_section_batches_chunks_instead_of_one_call_per_chunk():
    llm = _FakeLlm('{"concepts": [], "triples": []}')
    chunks = [
        _chunk(1, "3.2", "甲" * 30),
        _chunk(2, "3.2", "乙" * 30),
        _chunk(3, "3.2", "丙" * 30),
    ]

    KnowledgeExtractor(llm, max_chars=80).extract_document(_doc(chunks))

    assert len(llm.calls) == 2


def test_unparseable_payload_returns_empty_graph():
    llm = _FakeLlm("模型没有按契约输出 JSON，只是一段自然语言。")

    graph = KnowledgeExtractor(llm).extract_document(_doc([_chunk(1, "3.2", "一些正文。")]))

    assert graph.nodes == []
    assert graph.relations == []


def test_llm_unavailable_error_propagates():
    llm = _FakeLlm("", raise_exc=True)

    with pytest.raises(LlmUnavailableError):
        KnowledgeExtractor(llm).extract_document(_doc([_chunk(1, "3.2", "正文。")]))


def test_empty_document_skips_llm():
    llm = _FakeLlm('{"concepts": [], "triples": []}')

    graph = KnowledgeExtractor(llm).extract_document(_doc([]))

    assert graph.nodes == []
    assert graph.relations == []
    assert llm.calls == []
