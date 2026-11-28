"""展示层子图 / 目录服务的单元测试。"""
from __future__ import annotations

from app.kg.schema import EntityType, KnowledgeNode, KnowledgeRelation, Provenance, RelationType
from app.kg.subgraph import SubgraphService, chapter_code_of, chapter_name_of


class FakeRepo:
    def __init__(self, nodes, relations):
        self.nodes = nodes
        self.relations = relations

    def list_nodes(self, course_ref, *, status=None):
        return self.nodes

    def list_relations(self, course_ref):
        return self.relations


def node(name: str, section: str, chapter: str | None = None) -> KnowledgeNode:
    return KnowledgeNode(
        type=EntityType.CONCEPT,
        name=name,
        chapter=chapter or section,
        course_ref="CS101",
        provenance=Provenance(doc="计算机网络_第4章.txt", section=section),
    )


def rel(source: str, target: str) -> KnowledgeRelation:
    return KnowledgeRelation(source=source, target=target, type=RelationType.RELATED)


def test_chapter_code_handles_section_file_appendix_and_preface():
    assert chapter_code_of("4.2.2 IP地址（续）") == "4"
    assert chapter_code_of("计算机网络_第4章.txt") == "4"
    assert chapter_code_of("附录A 部分习题的解答") == "A"
    assert chapter_code_of("前言") == "0"
    assert chapter_name_of("4") == "第4章 网络层"


def test_catalog_groups_counts_and_limits_samples():
    nodes = [node("4.1 概述", "4.1 概述"), node("4.2.1 IP", "4.2.1 IP"),
             node("4.2.2 IP地址", "4.2.2 IP地址"), node("4.2.3 IP地址与MAC", "4.2.3 IP地址与MAC"),
             node("4.2.4 地址解析", "4.2.4 地址解析"), node("4.2.5 IP数据报", "4.2.5 IP数据报"),
             node("5.1 传输层", "5.1 传输层")]
    relations = [rel("4.2.1 IP", "4.2.2 IP地址"), rel("4.2.1 IP", "4.2.3 IP地址与MAC")]
    service = SubgraphService(FakeRepo(nodes, relations))

    data = service.catalog("CS101", max_samples=4)

    assert data["totalNodes"] == 7
    chapters = {chapter["code"]: chapter for chapter in data["chapters"]}
    assert chapters["4"]["knowledgeCount"] == 6
    section = next(
        item for item in chapters["4"]["sections"] if item["name"] == "4.2.1 IP"
    )
    assert section["knowledgeCount"] == 1
    assert len(section["samples"]) == 1
    assert data["relationTypeCounts"] == {"RELATED": 2}


def test_overview_covers_chapters_and_returns_induced_edges():
    nodes = [
        node("4.1 概述", "4.1 概述"), node("4.2.1 IP", "4.2.1 IP"),
        node("5.1 传输层", "5.1 传输层"), node("5.2 UDP", "5.2 UDP"),
        node("5.3 TCP", "5.3 TCP"),
    ]
    relations = [rel("4.1 概述", "4.2.1 IP"), rel("5.2 UDP", "5.3 TCP")]
    service = SubgraphService(FakeRepo(nodes, relations))

    data = service.subgraph("CS101", mode="overview", page_size=20)

    assert {chapter_code_of(item["chapter"]) for item in data["nodes"]} == {"4", "5"}
    assert {edge["source"] for edge in data["relations"]} == {"4.1 概述", "5.2 UDP"}
    assert data["sampled"] is True
    assert data["hasMore"] is False


def test_chapter_mode_uses_anchor_and_neighborhood():
    nodes = [node("A", "4.1"), node("B", "4.2"), node("C", "4.3"), node("D", "4.4")]
    relations = [rel("A", "B"), rel("B", "C"), rel("C", "D")]
    service = SubgraphService(FakeRepo(nodes, relations))

    data = service.subgraph("CS101", mode="chapter", chapter="4", anchor="B", page_size=3)

    assert data["anchor"] == "B"
    assert {item["name"] for item in data["nodes"]} == {"B", "A", "C"}
    assert data["scopeNodes"] == 4
    assert data["sampled"] is True


def test_browse_is_paginated_and_has_more():
    nodes = [node(f"4.{index} 知识点", f"4.{index} 知识点") for index in range(45)]
    service = SubgraphService(FakeRepo(nodes, []))

    page1 = service.subgraph("CS101", mode="browse", chapter="4", page=1, page_size=20)
    page3 = service.subgraph("CS101", mode="browse", chapter="4", page=3, page_size=20)

    assert page1["scopeNodes"] == 45
    assert len(page1["nodes"]) == 20
    assert page1["pageCount"] == 3
    assert page1["hasMore"] is True
    assert page1["sampled"] is False
    assert len(page3["nodes"]) == 5
    assert page3["hasMore"] is False
