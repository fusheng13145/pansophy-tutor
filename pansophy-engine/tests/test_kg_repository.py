"""T2.3 图谱入库测试：节点/关系 MERGE 参数、溯源留痕、端点占位与不可用异常。"""
import app.kg.repository as repository
import pytest

from app.kg.repository import (
    GraphStoreUnavailableError,
    Neo4jGraphRepository,
)
from app.kg.schema import (
    EntityType,
    KnowledgeGraph,
    KnowledgeNode,
    KnowledgeRelation,
    NodeStatus,
    Provenance,
    RelationType,
)


class _FakeResult:
    def single(self):
        return None


class _FakeTx:
    def __init__(self) -> None:
        self.runs: list[tuple[str, dict]] = []

    def run(self, query: str, **params: dict):
        self.runs.append((query, params))
        return _FakeResult()


class _FakeTxContext:
    def __init__(self, tx: _FakeTx) -> None:
        self._tx = tx

    def __enter__(self) -> _FakeTx:
        return self._tx

    def __exit__(self, *args: object) -> bool:
        return False


class _FakeSession:
    def __init__(self) -> None:
        self.tx = _FakeTx()
        self.runs: list[tuple[str, dict]] = []

    def __enter__(self) -> "_FakeSession":
        return self

    def __exit__(self, *args: object) -> bool:
        return False

    def run(self, query: str, **params: dict) -> None:
        self.runs.append((query, params))

    def begin_transaction(self) -> _FakeTxContext:
        return _FakeTxContext(self.tx)


class _FakeDriver:
    def __init__(self, *, fail_connect: bool = False) -> None:
        self.sessions: list[_FakeSession] = []
        self.closed = False
        self._fail_connect = fail_connect

    def verify_connectivity(self) -> None:
        if self._fail_connect:
            raise RuntimeError("connect refused")

    def session(self) -> _FakeSession:
        session = _FakeSession()
        self.sessions.append(session)
        return session

    def close(self) -> None:
        self.closed = True


def _prov() -> Provenance:
    return Provenance(doc="教材.pdf", section="3.3", chunk_index=1, evidence="TCP 可靠传输")


def _repository(driver: _FakeDriver) -> Neo4jGraphRepository:
    return Neo4jGraphRepository("bolt://localhost:7687", "neo4j", "", driver=driver)


def _graph() -> KnowledgeGraph:
    nodes = [
        KnowledgeNode(
            type=EntityType.CONCEPT, name="TCP协议", definition="可靠传输协议",
            aliases=["传输控制协议"], course_ref="CS101", provenance=_prov(),
        ),
        KnowledgeNode(
            type=EntityType.CONCEPT, name="传输层", course_ref="CS101", provenance=_prov(),
        ),
    ]
    relations = [
        KnowledgeRelation(
            source="传输层", target="TCP协议", type=RelationType.CONTAINS,
            raw_label="包含", confidence=0.8, provenance=_prov(),
        )
    ]
    return KnowledgeGraph(course_ref="CS101", nodes=nodes, relations=relations)


def test_upsert_writes_nodes_and_relations_with_summary():
    driver = _FakeDriver()
    summary = _repository(driver).upsert_graph(_graph())

    assert summary.nodes_upserted == 2
    assert summary.relations_upserted == 1
    tx = driver.sessions[0].tx
    assert len(tx.runs) == 2
    node_params = tx.runs[0][1]
    rel_params = tx.runs[1][1]
    assert len(node_params["nodes"]) == 2
    assert len(rel_params["rels"]) == 1


def test_node_upsert_does_not_overwrite_existing_chapter_with_null():
    driver = _FakeDriver()
    _repository(driver).upsert_graph(_graph())

    query = driver.sessions[0].tx.runs[0][0]
    assert "k.chapter = COALESCE(n.chapter, k.chapter)" in query
    assert "k.prov_section = COALESCE(n.prov_section, k.prov_section)" in query


def test_node_props_carry_status_definition_aliases_and_provenance():
    driver = _FakeDriver()
    _repository(driver).upsert_graph(_graph())

    node = next(n for n in driver.sessions[0].tx.runs[0][1]["nodes"] if n["name"] == "TCP协议")
    assert node["type"] == EntityType.CONCEPT.value
    assert node["status"] == NodeStatus.CANDIDATE.value
    assert node["definition"] == "可靠传输协议"
    assert node["aliases"] == ["传输控制协议"]
    assert node["course_ref"] == "CS101"
    assert node["prov_doc"] == "教材.pdf"
    assert node["prov_section"] == "3.3"
    assert node["prov_chunk_index"] == 1
    assert node["prov_evidence"] == "TCP 可靠传输"


def test_relation_payload_keeps_controlled_type_and_raw_label():
    driver = _FakeDriver()
    _repository(driver).upsert_graph(_graph())

    rel = driver.sessions[0].tx.runs[1][1]["rels"][0]
    assert rel["source"] == "传输层"
    assert rel["target"] == "TCP协议"
    assert rel["type"] == RelationType.CONTAINS.value
    assert rel["raw_label"] == "包含"
    assert rel["confidence"] == 0.8
    assert rel["prov_doc"] == "教材.pdf"


def test_missing_endpoint_gets_candidate_placeholder_node():
    graph = KnowledgeGraph(
        course_ref="CS101",
        nodes=[KnowledgeNode(type=EntityType.CONCEPT, name="TCP协议", course_ref="CS101", provenance=_prov())],
        relations=[KnowledgeRelation(source="传输层", target="TCP协议", type=RelationType.PRECEDES)],
    )
    driver = _FakeDriver()
    summary = _repository(driver).upsert_graph(graph)

    assert summary.nodes_upserted == 2
    names = {n["name"] for n in driver.sessions[0].tx.runs[0][1]["nodes"]}
    assert names == {"TCP协议", "传输层"}
    placeholder = next(n for n in driver.sessions[0].tx.runs[0][1]["nodes"] if n["name"] == "传输层")
    assert placeholder["status"] == NodeStatus.CANDIDATE.value
    assert placeholder["definition"] is None


def test_placeholder_chapter_falls_back_to_relation_section():
    graph = KnowledgeGraph(
        course_ref="CS101",
        nodes=[KnowledgeNode(type=EntityType.CONCEPT, name="TCP协议", course_ref="CS101", provenance=_prov())],
        relations=[
            KnowledgeRelation(
                source="传输层",
                target="TCP协议",
                type=RelationType.PRECEDES,
                provenance=_prov(),
            )
        ],
    )
    driver = _FakeDriver()
    _repository(driver).upsert_graph(graph)

    placeholder = next(n for n in driver.sessions[0].tx.runs[0][1]["nodes"] if n["name"] == "传输层")
    assert placeholder["chapter"] == "3.3"
    assert placeholder["prov_section"] == "3.3"


def test_connect_failure_raises_unavailable(monkeypatch):
    class _BrokenDriver:
        def verify_connectivity(self) -> None:
            raise RuntimeError("connect refused")

    class _BrokenGraphDatabase:
        @staticmethod
        def driver(uri: str, auth: object):
            return _BrokenDriver()

    monkeypatch.setattr(repository, "GraphDatabase", _BrokenGraphDatabase)
    with pytest.raises(GraphStoreUnavailableError):
        Neo4jGraphRepository("bolt://localhost:7687", "neo4j", "")


def test_write_failure_is_wrapped_as_unavailable():
    class _BrokenSession(_FakeSession):
        def begin_transaction(self):
            raise RuntimeError("transaction boom")

    class _BrokenDriver(_FakeDriver):
        def session(self):
            session = _BrokenSession()
            self.sessions.append(session)
            return session

    with pytest.raises(GraphStoreUnavailableError):
        _repository(_BrokenDriver()).upsert_graph(_graph())


def test_close_closes_driver():
    driver = _FakeDriver()
    _repository(driver).close()
    assert driver.closed is True


def test_upsert_node_delegates_single_node():
    driver = _FakeDriver()
    node = KnowledgeNode(type=EntityType.CONCEPT, name="UDP协议", course_ref="CS101")
    summary = _repository(driver).upsert_node(node)

    assert summary.nodes_upserted == 1
    node_payload = driver.sessions[0].tx.runs[0][1]["nodes"]
    assert len(node_payload) == 1
    assert node_payload[0]["name"] == "UDP协议"


def test_upsert_relation_delegates_single_relation():
    driver = _FakeDriver()
    rel = KnowledgeRelation(source="传输层", target="UDP协议", type=RelationType.RELATED)
    summary = _repository(driver).upsert_relation(rel, "CS101")

    assert summary.relations_upserted == 1
    rel_payload = driver.sessions[0].tx.runs[1][1]["rels"]
    assert len(rel_payload) == 1
    assert rel_payload[0]["target"] == "UDP协议"
