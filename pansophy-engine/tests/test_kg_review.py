"""T2.4 校验测试：重复检测分组、服务编排透传，以及仓储变更 Cypher 的参数与命中判定。"""
from __future__ import annotations

import pytest

from app.kg.repository import GraphStoreUnavailableError, Neo4jGraphRepository, WriteSummary
from app.kg.review import KgValidationError, ReviewService, find_merge_suggestions
from app.kg.schema import EntityType, KnowledgeNode, KnowledgeRelation, NodeStatus, RelationType


# ── 纯函数：自动重复检测 ──────────────────────────────────────────────────

def _node(name: str, aliases: list[str] | None = None) -> KnowledgeNode:
    return KnowledgeNode(
        type=EntityType.CONCEPT, name=name, aliases=aliases or [], course_ref="CS101"
    )


def test_group_by_normalized_name():
    nodes = [_node("TCP 协议"), _node("tcp协议")]
    suggestions = find_merge_suggestions(nodes)

    assert len(suggestions) == 1
    assert suggestions[0].members == ["TCP 协议", "tcp协议"]
    assert suggestions[0].reason == "归一名称一致"


def test_group_by_alias_overlap():
    nodes = [_node("OSI模型", aliases=["七层体系"]), _node("七层体系")]
    suggestions = find_merge_suggestions(nodes)

    assert len(suggestions) == 1
    assert set(suggestions[0].members) == {"OSI模型", "七层体系"}
    assert suggestions[0].reason == "别名相交"


def test_no_duplicate_returns_empty():
    nodes = [_node("TCP协议"), _node("UDP协议"), _node("IP协议")]
    assert find_merge_suggestions(nodes) == []


def test_single_node_has_no_suggestion():
    assert find_merge_suggestions([_node("TCP协议")]) == []


# ── 服务编排：内存仓储 ────────────────────────────────────────────────────

class _FakeRepository:
    def __init__(self, nodes: list[KnowledgeNode] | None = None,
                 relations: list[KnowledgeRelation] | None = None) -> None:
        self._nodes = nodes or []
        self._relations = relations or []
        self.calls: list[tuple[str, dict]] = []
        self.merge_result = WriteSummary(nodes_upserted=1, relations_upserted=1)

    def upsert_graph(self, graph):
        return WriteSummary(nodes_upserted=0, relations_upserted=0)

    def upsert_node(self, node):
        self.calls.append(("upsert_node", {"name": node.name}))

    def upsert_relation(self, rel, course_ref):
        self.calls.append(("upsert_relation", {"source": rel.source, "target": rel.target,
                                               "type": rel.type}))

    def list_nodes(self, course_ref, *, status=None):
        return self._nodes

    def list_relations(self, course_ref):
        return self._relations

    def set_node_status(self, course_ref, name, status, *, updated_by=None):
        self.calls.append(("set_status", {"course": course_ref, "name": name,
                                         "status": status, "by": updated_by}))
        return True

    def update_node(self, course_ref, name, *, definition=None, aliases=None,
                    chapter=None, updated_by=None):
        self.calls.append(("update_node", {"course": course_ref, "name": name,
                                           "definition": definition, "aliases": aliases,
                                           "chapter": chapter, "by": updated_by}))
        return True

    def rename_node(self, course_ref, name, new_name, *, updated_by=None):
        self.calls.append(("rename", {"course": course_ref, "name": name, "new": new_name}))
        return True

    def delete_node(self, course_ref, name):
        self.calls.append(("delete_node", {"course": course_ref, "name": name}))
        return True

    def merge_nodes(self, course_ref, primary, duplicates, *, updated_by=None):
        self.calls.append(("merge", {"course": course_ref, "primary": primary,
                                     "duplicates": duplicates, "by": updated_by}))
        return self.merge_result

    def update_relation(self, course_ref, source, target, *, rel_type=None,
                        raw_label=None, updated_by=None):
        self.calls.append(("update_rel", {"course": course_ref, "source": source,
                                          "target": target, "type": rel_type,
                                          "raw": raw_label}))
        return True

    def delete_relation(self, course_ref, source, target):
        self.calls.append(("delete_rel", {"course": course_ref, "source": source,
                                          "target": target}))
        return True

    def close(self) -> None:
        pass


def test_approve_marks_node_approved():
    repo = _FakeRepository()
    ReviewService(repo).approve("CS101", "TCP协议", by="teacher")

    call = repo.calls[0]
    assert call[0] == "set_status"
    assert call[1]["status"] is NodeStatus.APPROVED
    assert call[1]["by"] == "teacher"


def test_reject_deletes_node_and_its_edges():
    repo = _FakeRepository()
    ReviewService(repo).reject("CS101", "TCP协议")

    assert repo.calls == [("delete_node", {"course": "CS101", "name": "TCP协议"})]


def test_merge_passes_primary_and_duplicates():
    repo = _FakeRepository()
    summary = ReviewService(repo).merge("CS101", "TCP协议", ["传输控制协议"], by="teacher")

    assert summary == repo.merge_result
    assert repo.calls == [("merge", {"course": "CS101", "primary": "TCP协议",
                                      "duplicates": ["传输控制协议"], "by": "teacher"})]


def test_update_node_passes_only_given_fields():
    repo = _FakeRepository()
    ReviewService(repo).update("CS101", "TCP协议", definition="可靠传输", by="teacher")

    call = repo.calls[0]
    assert call[0] == "update_node"
    assert call[1]["definition"] == "可靠传输"
    assert call[1]["aliases"] is None
    assert call[1]["chapter"] is None


def test_update_relation_passes_controlled_type():
    repo = _FakeRepository()
    ReviewService(repo).update_relation(
        "CS101", "传输层", "TCP协议", rel_type=RelationType.CONTAINS, raw_label="包含"
    )

    call = repo.calls[0]
    assert call[0] == "update_rel"
    assert call[1]["type"] is RelationType.CONTAINS
    assert call[1]["raw"] == "包含"


def test_suggest_merges_reads_nodes():
    repo = _FakeRepository([_node("TCP 协议"), _node("tcp协议")])
    suggestions = ReviewService(repo).suggest_merges("CS101")

    assert len(suggestions) == 1
    assert suggestions[0].members == ["TCP 协议", "tcp协议"]


# ── 人工补录校验（CR-2 / CR-6）───────────────────────────────────────────────

def _relation(source: str, target: str, rel_type: RelationType = RelationType.CONTAINS) -> KnowledgeRelation:
    return KnowledgeRelation(source=source, target=target, type=rel_type)


def test_add_relation_links_existing_endpoints():
    repo = _FakeRepository([_node("传输层"), _node("TCP协议")])
    ReviewService(repo).add_relation("CS101", _relation("传输层", "TCP协议"))

    assert repo.calls == [("upsert_relation", {"source": "传输层", "target": "TCP协议",
                                               "type": RelationType.CONTAINS})]


def test_add_relation_rejects_self_loop():
    repo = _FakeRepository([_node("TCP协议")])

    with pytest.raises(KgValidationError, match="不能连接节点自身"):
        ReviewService(repo).add_relation("CS101", _relation("TCP协议", "TCP协议"))

    assert repo.calls == []


def test_add_relation_rejects_missing_endpoint():
    repo = _FakeRepository([_node("传输层")])

    with pytest.raises(KgValidationError, match="终点知识点不存在"):
        ReviewService(repo).add_relation("CS101", _relation("传输层", "TCP协议"))

    assert repo.calls == []


def test_add_relation_rejects_duplicate():
    existing = _relation("传输层", "TCP协议", RelationType.CONTAINS)
    repo = _FakeRepository([_node("传输层"), _node("TCP协议")], [existing])

    with pytest.raises(KgValidationError, match="已存在"):
        ReviewService(repo).add_relation("CS101", _relation("传输层", "TCP协议"))

    assert repo.calls == []


def test_add_node_rejects_blank_name():
    repo = _FakeRepository()

    with pytest.raises(KgValidationError, match="知识点名称不能为空"):
        ReviewService(repo).add_node(_node("   "))

    assert repo.calls == []


# ── 仓储层：Cypher 参数与命中判定 ──────────────────────────────────────────

class _SingleResult:
    def __init__(self, record: dict | None) -> None:
        self._record = record

    def single(self):
        return self._record


class _ListResult:
    def __init__(self, records: list[dict]) -> None:
        self._records = records

    def single(self):
        return self._records[0] if self._records else None

    def __iter__(self):
        return iter(self._records)


class _FakeTx:
    def __init__(self) -> None:
        self.runs: list[tuple[str, dict]] = []

    def run(self, query: str, **params: dict):
        self.runs.append((query, params))
        return _ListResult([])


class _FakeTxContext:
    def __init__(self, tx: _FakeTx) -> None:
        self._tx = tx

    def __enter__(self) -> _FakeTx:
        return self._tx

    def __exit__(self, *args: object) -> bool:
        return False


class _FakeSession:
    def __init__(self, single: dict | None) -> None:
        self.tx = _FakeTx()
        self.single = single

    def __enter__(self) -> "_FakeSession":
        return self

    def __exit__(self, *args: object) -> bool:
        return False

    def run(self, query: str, **params: dict):
        self.tx.runs.append((query, params))
        return _SingleResult(self.single)

    def begin_transaction(self) -> _FakeTxContext:
        return _FakeTxContext(self.tx)


class _FakeDriver:
    def __init__(self, single: dict | None = None) -> None:
        self._session = _FakeSession(single)

    def verify_connectivity(self) -> None:
        pass

    def session(self) -> _FakeSession:
        return self._session

    def close(self) -> None:
        pass


def _repo(driver: _FakeDriver) -> Neo4jGraphRepository:
    return Neo4jGraphRepository("bolt://localhost:7687", "neo4j", "", driver=driver)


def test_set_node_status_passes_status_and_auditor():
    driver = _FakeDriver({"name": "TCP协议"})
    hit = _repo(driver).set_node_status(
        "CS101", "TCP协议", NodeStatus.APPROVED, updated_by="teacher"
    )

    assert hit is True
    _, params = driver.session().tx.runs[0]
    assert params["status"] == NodeStatus.APPROVED.value
    assert params["by"] == "teacher"


def test_missing_node_status_returns_false():
    driver = _FakeDriver(None)
    assert _repo(driver).set_node_status("CS101", "缺失", NodeStatus.PENDING) is False


def test_update_node_only_sets_given_fields():
    driver = _FakeDriver({"name": "TCP协议"})
    _repo(driver).update_node("CS101", "TCP协议", definition="可靠传输")

    query, params = driver.session().tx.runs[0]
    assert "n.definition = $definition" in query
    assert "n.aliases" not in query
    assert params["definition"] == "可靠传输"


def test_delete_node_detaches_edges():
    driver = _FakeDriver({"name": "TCP协议"})
    hit = _repo(driver).delete_node("CS101", "TCP协议")

    assert hit is True
    delete_query, delete_params = driver.session().tx.runs[1]
    assert "DETACH DELETE" in delete_query
    assert delete_params == {"c": "CS101", "name": "TCP协议"}


def test_merge_missing_primary_raises_unavailable():
    driver = _FakeDriver(None)
    with pytest.raises(GraphStoreUnavailableError, match="主节点不存在"):
        _repo(driver).merge_nodes("CS101", "主节点", ["副本"])


def test_merge_migrates_edges_and_removes_duplicate():
    driver = _FakeDriver({"aliases": ["已有别名"]})
    tx = driver.session().tx

    # 主节点查询命中；后续边迁移 / 删除由事务内 tx.run 记录。
    def run(query: str, **params: dict):
        tx.runs.append((query, params))
        if "MATCH (p:KnowledgeNode" in query:
            return _SingleResult({"aliases": ["已有别名"]})
        if "MATCH (dup:KnowledgeNode" in query:
            return _ListResult([{
                "dir": "out", "other": "传输层", "type": RelationType.CONTAINS.value,
                "raw_label": "包含", "confidence": 0.8,
            }])
        if "DETACH DELETE d" in query:
            return _SingleResult(None)
        if "MATCH (d:KnowledgeNode" in query:
            return _SingleResult({"aliases": []})
        return _ListResult([])

    tx.run = run  # type: ignore[method-assign]

    summary = _repo(driver).merge_nodes("CS101", "TCP协议", ["传输控制协议"], updated_by="teacher")

    assert summary.nodes_upserted == 1
    queries = [q for q, _ in tx.runs]
    assert any("DETACH DELETE d" in q for q in queries)
    assert any("MERGE (pri)-[e:RELATES" in q for q in queries)
    dup_alias = [p for q, p in tx.runs if "p.aliases = $aliases" in q]
    assert dup_alias[0]["aliases"] == ["已有别名"]
