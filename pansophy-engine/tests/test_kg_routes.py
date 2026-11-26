"""T2.5 图谱管理端点测试：请求解析、信封包装与服务方法透传（不连真实库）。"""
from fastapi.testclient import TestClient

from app.main import app
from app.kg.routes import get_review_service
from app.kg.schema import (
    EntityType, KnowledgeNode, KnowledgeRelation, NodeStatus, RelationType,
)
from app.kg.review import MergeSuggestion, ReviewService
from app.kg.repository import WriteSummary


class FakeReview(ReviewService):
    """记录调用的桩服务；不触达仓储。"""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.nodes = [
            KnowledgeNode(type=EntityType.CONCEPT, name="TCP协议",
                          definition="可靠传输", course_ref="CS101")
        ]
        self.relations = [
            KnowledgeRelation(source="传输层", target="TCP协议", type=RelationType.CONTAINS)
        ]

    def list_nodes(self, course_ref, *, status=None):
        self.calls.append(("list_nodes", {"course": course_ref, "status": status}))
        return self.nodes

    def list_relations(self, course_ref):
        self.calls.append(("list_relations", {"course": course_ref}))
        return self.relations

    def suggest_merges(self, course_ref):
        return [MergeSuggestion(primary="TCP协议", members=["TCP协议", "tcp协议"],
                                reason="归一名称一致")]

    def add_node(self, node):
        self.calls.append(("add_node", {"node": node}))
        return node

    def add_relation(self, course_ref, rel):
        self.calls.append(("add_relation", {"course": course_ref, "rel": rel}))
        return rel

    def rename(self, course_ref, name, new_name, *, by=None):
        self.calls.append(("rename", {"course": course_ref, "name": name,
                                      "new": new_name, "by": by}))
        return True

    def update(self, course_ref, name, *, definition=None, aliases=None,
               chapter=None, by=None):
        self.calls.append(("update", {"course": course_ref, "name": name,
                                      "definition": definition, "aliases": aliases,
                                      "chapter": chapter, "by": by}))
        return True

    def reject(self, course_ref, name):
        self.calls.append(("reject", {"course": course_ref, "name": name}))
        return True

    def set_status(self, course_ref, name, status, *, by=None):
        self.calls.append(("set_status", {"course": course_ref, "name": name,
                                          "status": status, "by": by}))
        return True

    def merge(self, course_ref, primary, duplicates, *, by=None):
        self.calls.append(("merge", {"course": course_ref, "primary": primary,
                                     "duplicates": duplicates, "by": by}))
        return WriteSummary(nodes_upserted=1, relations_upserted=1)

    def update_relation(self, course_ref, source, target, *, rel_type=None,
                        raw_label=None, by=None):
        self.calls.append(("update_relation", {"course": course_ref, "source": source,
                                               "target": target, "type": rel_type,
                                               "raw": raw_label, "by": by}))
        return True

    def delete_relation(self, course_ref, source, target):
        self.calls.append(("delete_relation", {"course": course_ref, "source": source,
                                               "target": target}))
        return True


def _client(fake: FakeReview) -> TestClient:
    app.dependency_overrides[get_review_service] = lambda: fake
    return TestClient(app)


def test_list_nodes_wraps_envelope_and_filters():
    fake = FakeReview()
    client = _client(fake)

    resp = client.get("/api/v1/kg/nodes", params={"course_ref": "CS101", "status": "CANDIDATE"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 0
    assert body["data"]["nodes"][0]["name"] == "TCP协议"
    assert fake.calls[0][0] == "list_nodes"
    assert fake.calls[0][1]["status"] is NodeStatus.CANDIDATE


def test_list_relations():
    fake = FakeReview()
    client = _client(fake)

    resp = client.get("/api/v1/kg/relations", params={"course_ref": "CS101"})

    assert resp.status_code == 200
    rel = resp.json()["data"]["relations"][0]
    assert rel["source"] == "传输层"
    assert rel["type"] == RelationType.CONTAINS.value


def test_suggestions():
    fake = FakeReview()
    client = _client(fake)

    resp = client.get("/api/v1/kg/suggestions", params={"course_ref": "CS101"})

    suggestion = resp.json()["data"]["suggestions"][0]
    assert suggestion["primary"] == "TCP协议"
    assert suggestion["members"] == ["TCP协议", "tcp协议"]


def test_create_node_records_operator():
    fake = FakeReview()
    client = _client(fake)

    resp = client.post("/api/v1/kg/nodes?course_ref=CS101",
                       json={"name": "UDP协议", "definition": "无连接传输",
                             "aliases": ["用户数据报协议"]},
                       headers={"X-Username": "teacher"})

    assert resp.status_code == 200
    assert fake.calls[0][0] == "add_node"
    node = fake.calls[0][1]["node"]
    assert node.name == "UDP协议"
    assert node.status is NodeStatus.CANDIDATE
    assert node.course_ref == "CS101"


def test_update_node_renames_then_updates():
    fake = FakeReview()
    client = _client(fake)

    resp = client.put("/api/v1/kg/nodes/TCP协议?course_ref=CS101",
                      json={"new_name": "TCP", "definition": "可靠传输协议"},
                      headers={"X-Username": "teacher"})

    assert resp.status_code == 200
    assert fake.calls[0][0] == "rename"
    assert fake.calls[0][1]["new"] == "TCP"
    assert fake.calls[1][0] == "update"
    assert fake.calls[1][1]["name"] == "TCP"
    assert fake.calls[1][1]["by"] == "teacher"


def test_delete_node():
    fake = FakeReview()
    client = _client(fake)

    resp = client.delete("/api/v1/kg/nodes/TCP协议", params={"course_ref": "CS101"})

    assert resp.json()["data"]["removed"] is True
    assert fake.calls[0][0] == "reject"


def test_change_status():
    fake = FakeReview()
    client = _client(fake)

    resp = client.post("/api/v1/kg/nodes/TCP协议/status?course_ref=CS101",
                       json={"status": "APPROVED"}, headers={"X-Username": "teacher"})

    assert resp.json()["data"]["status"] == "APPROVED"
    assert fake.calls[0][1]["status"] is NodeStatus.APPROVED


def test_create_relation():
    fake = FakeReview()
    client = _client(fake)

    resp = client.post("/api/v1/kg/relations?course_ref=CS101",
                       json={"source": "传输层", "target": "UDP协议",
                             "type": "RELATED", "raw_label": "相关"})

    assert fake.calls[0][0] == "add_relation"
    rel = fake.calls[0][1]["rel"]
    assert rel.source == "传输层"
    assert rel.type is RelationType.RELATED


def test_update_and_delete_relation():
    fake = FakeReview()
    client = _client(fake)

    client.put("/api/v1/kg/relations?course_ref=CS101",
               json={"source": "传输层", "target": "TCP协议", "type": "CONTAINS"})
    client.delete("/api/v1/kg/relations",
                  params={"course_ref": "CS101", "source": "传输层", "target": "TCP协议"})

    assert fake.calls[0][0] == "update_relation"
    assert fake.calls[0][1]["type"] is RelationType.CONTAINS
    assert fake.calls[1][0] == "delete_relation"


def test_merge_nodes():
    fake = FakeReview()
    client = _client(fake)

    resp = client.post("/api/v1/kg/merge?course_ref=CS101",
                       json={"primary": "TCP协议", "duplicates": ["tcp协议"]},
                       headers={"X-Username": "teacher"})

    assert resp.status_code == 200
    assert fake.calls[0][0] == "merge"
    assert fake.calls[0][1]["duplicates"] == ["tcp协议"]
    assert fake.calls[0][1]["by"] == "teacher"
