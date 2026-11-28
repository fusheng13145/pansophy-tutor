"""T3.3 图谱增强与上下文拼装测试：实体对齐、单跳子图、降级与提示词/溯源映射。"""
import pytest

from app.kg.repository import GraphStoreUnavailableError
from app.kg.schema import (
    EntityType,
    KnowledgeNode,
    KnowledgeRelation,
    RelationType,
)
from app.rag.context import assemble_messages, extract_citations, graph_block
from app.rag.graph_context import GraphContext, GraphContextBuilder, match_nodes
from app.rag.models import EmbeddingRecord, SearchHit


class _FakeRepository:
    def __init__(self, nodes: list[KnowledgeNode], relations: list[KnowledgeRelation],
                 *, fail: bool = False) -> None:
        self._nodes = nodes
        self._relations = relations
        self._fail = fail

    def list_nodes(self, course_ref: str, *, status=None) -> list[KnowledgeNode]:
        if self._fail:
            raise GraphStoreUnavailableError("neo4j down")
        return self._nodes

    def list_relations(self, course_ref: str) -> list[KnowledgeRelation]:
        if self._fail:
            raise GraphStoreUnavailableError("neo4j down")
        return self._relations


def _node(name: str, aliases: list[str] | None = None, definition: str | None = None) -> KnowledgeNode:
    return KnowledgeNode(
        type=EntityType.CONCEPT, name=name, aliases=aliases or [],
        definition=definition, course_ref="CS101",
    )


def _hit(record_id: str, text: str, meta: dict[str, str]) -> SearchHit:
    return SearchHit(
        record=EmbeddingRecord(id=record_id, text=text, vector=[], meta=meta),
        score=0.9,
    )


# ── 实体对齐 ──────────────────────────────────────────────────────────────

def test_match_nodes_by_name_and_alias():
    nodes = [
        _node("TCP协议", aliases=["传输控制协议"], definition="可靠传输"),
        _node("UDP协议", aliases=["用户数据报协议"]),
        _node("HTTP"),
    ]

    matched = match_nodes("传输控制协议是如何工作的", nodes)

    assert [node.name for node in matched] == ["TCP协议"]


def test_match_nodes_skips_too_short_terms():
    nodes = [_node("A"), _node("TCP")]

    matched = match_nodes("地址分配与转发", nodes)

    # 单字符术语不参与包含匹配，避免误命中；2 字母缩写（TCP）保留
    assert matched == []


def test_match_nodes_prefers_full_name_and_suppresses_generic_terms():
    nodes = [
        _node("网络"),
        _node("计算机网络"),
        _node("协议"),
        _node("ARP"),
        _node("网络协议"),
    ]

    matched = match_nodes("ARP 协议的作用是什么？", nodes)
    assert [node.name for node in matched][0] == "ARP"
    assert "网络" not in [node.name for node in matched]
    assert "协议" not in [node.name for node in matched]

    matched = match_nodes("计算机网络有哪些性能指标？", nodes)
    assert [node.name for node in matched][0] == "计算机网络"
    assert "网络" not in [node.name for node in matched]


def test_match_nodes_tolerates_node_name_token_variant():
    nodes = [_node("OSI"), _node("OSI分层概念"), _node("TCP/IP体系")]

    matched = match_nodes("OSI 参考模型分为哪七层？", nodes)

    assert [node.name for node in matched][:2] == ["OSI", "OSI分层概念"]


def test_builder_collects_one_hop_neighbors_and_relations():
    nodes = [
        _node("传输层", definition="端到端通信层次"),
        _node("TCP协议", definition="可靠传输"),
        _node("UDP协议", definition="无连接传输"),
    ]
    relations = [
        KnowledgeRelation(source="传输层", target="TCP协议", type=RelationType.CONTAINS),
        KnowledgeRelation(source="传输层", target="UDP协议", type=RelationType.CONTAINS),
    ]
    builder = GraphContextBuilder(_FakeRepository(nodes, relations))

    graph = builder.build("TCP协议有什么特点", "CS101")

    assert [node.name for node in graph.matched] == ["TCP协议"]
    # 严格单跳：仅与命中节点直接相连的对端作为邻居；UDP 经传输层二跳，不纳入
    neighbor_names = {node.name for node in graph.neighbors}
    assert neighbor_names == {"传输层"}
    hop_targets = {(rel.source, rel.target) for rel in graph.relations}
    assert hop_targets == {("传输层", "TCP协议")}
    assert not graph.degraded


def test_builder_degrades_when_graph_store_unavailable():
    builder = GraphContextBuilder(_FakeRepository([], [], fail=True))

    graph = builder.build("任意问题", "CS101")

    assert graph.degraded
    assert graph.is_empty


# ── 上下文拼装 ────────────────────────────────────────────────────────────

def test_assemble_messages_includes_history_and_context():
    nodes = [_node("TCP协议", definition="可靠传输")]
    relations = [KnowledgeRelation(source="传输层", target="TCP协议", type=RelationType.CONTAINS)]
    graph = GraphContextBuilder(_FakeRepository(nodes, relations)).build("TCP", "CS101")
    hits = [_hit("c1", "TCP 提供可靠的面向连接传输", {"doc": "教材.pdf", "section": "5.9"})]

    messages = assemble_messages(
        "TCP 如何保证可靠传输？", hits, graph,
        history=[{"role": "user", "content": "什么是传输层？"},
                 {"role": "assistant", "content": "传输层负责端到端通信。"}],
    )

    roles = [m["role"] for m in messages]
    assert roles == ["system", "user", "assistant", "user"]
    assert "课程资料片段" in messages[-1]["content"]
    assert "TCP协议" in messages[-1]["content"]


def test_assemble_messages_marks_empty_retrieval():
    graph = GraphContextBuilder(_FakeRepository([], [])).build("未知问题", "CS101")

    messages = assemble_messages("未知问题", [], graph)

    assert "无召回文本片段" in messages[-1]["content"]


def test_graph_block_empty_when_no_matched():
    graph = GraphContext(neighbors=[], matched=[], relations=[])
    assert graph_block(graph) == ""


# ── 溯源映射 ──────────────────────────────────────────────────────────────

def test_extract_citations_dedupes_text_and_graph_sources():
    hits = [
        _hit("c1", "TCP 可靠传输", {"doc": "教材.pdf", "section": "5.9", "evidence": "滑动窗口"}),
        _hit("c1", "TCP 可靠传输", {"doc": "教材.pdf", "section": "5.9", "evidence": "滑动窗口"}),
    ]
    graph = GraphContext(matched=[_node("TCP协议", definition="可靠传输")])

    citations = extract_citations(hits, graph)

    assert len(citations) == 2
    text_source = next(c for c in citations if c.doc == "教材.pdf")
    concept_source = next(c for c in citations if c.doc == "知识点")
    assert text_source.section == "5.9"
    assert concept_source.section == "TCP协议"


# ── T3.4 补强：通识口径、限量与截断 ──────────────────────────────────────────

def test_assemble_messages_uses_general_prompt_for_general_query():
    graph = GraphContext()

    general = assemble_messages("什么是网络协议", [], graph, general_knowledge=True)
    course = assemble_messages("什么是网络协议", [], graph, general_knowledge=False)

    assert "一般常识" in general[0]["content"]
    assert "教学助教" in course[0]["content"]


def test_node_definition_is_truncated_in_graph_block():
    long_definition = "概念" * 120  # 240 字，超过 200 字上限
    graph = GraphContext(matched=[_node("长定义节点", definition=long_definition)])

    block = graph_block(graph)

    assert "…" in block
    assert long_definition not in block


def test_match_nodes_caps_at_five_points():
    nodes = [_node(f"术语{i}") for i in range(6)]
    query = " ".join(f"术语{i}" for i in range(6))

    matched = match_nodes(query, nodes)

    assert len(matched) == 5


def test_prerequisite_relations_capped_at_three():
    nodes = [_node("传输层"), _node("A"), _node("B"), _node("C"), _node("D")]
    relations = [
        KnowledgeRelation(source=f"{chr(65 + i)}", target="传输层", type=RelationType.PRECEDES)
        for i in range(4)
    ]
    builder = GraphContextBuilder(_FakeRepository(nodes, relations))

    graph = builder.build("传输层", "CS101")

    prerequisites = [r for r in graph.relations if r.type == RelationType.PRECEDES]
    assert len(prerequisites) == 3
