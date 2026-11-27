"""T5.4 学习路径规划测试：前驱反查、拓扑排序、深度截断、成环兜底与别名对齐。"""
from app.kg.path import plan_path
from app.kg.schema import (
    EntityType,
    KnowledgeNode,
    KnowledgeRelation,
    RelationType,
)


def _node(name: str, aliases: list[str] | None = None) -> KnowledgeNode:
    return KnowledgeNode(
        type=EntityType.CONCEPT, name=name, aliases=aliases or [], course_ref="CS101",
    )


def _rel(source: str, target: str, rel_type: RelationType) -> KnowledgeRelation:
    return KnowledgeRelation(source=source, target=target, type=rel_type)


def test_plan_reverses_prerequisites_and_topo_orders():
    nodes = [_node("数据结构"), _node("协议基础"), _node("IP地址"), _node("TCP协议")]
    relations = [
        _rel("数据结构", "协议基础", RelationType.PRECEDES),
        _rel("协议基础", "IP地址", RelationType.PRECEDES),
        _rel("IP地址", "TCP协议", RelationType.PRECEDES),
        # 包含关系不参与前驱拓扑
        _rel("数据结构", "协议基础", RelationType.CONTAINS),
    ]

    plan = plan_path(nodes, relations, "TCP协议")

    assert plan.matched is True
    assert plan.target == "TCP协议"
    assert [node.name for node in plan.nodes] == [
        "数据结构", "协议基础", "IP地址", "TCP协议",
    ]
    assert plan.depth == 3
    edge_pairs = {(r.source, r.target) for r in plan.edges}
    assert edge_pairs == {
        ("数据结构", "协议基础"), ("协议基础", "IP地址"), ("IP地址", "TCP协议"),
    }


def test_plan_target_not_found_returns_empty():
    nodes = [_node("TCP协议")]
    relations: list[KnowledgeRelation] = []

    plan = plan_path(nodes, relations, "不存在的知识点")

    assert plan.matched is False
    assert plan.nodes == []
    assert plan.edges == []
    assert plan.message


def test_plan_matches_by_alias():
    nodes = [_node("TCP协议", aliases=["传输控制协议"])]
    relations: list[KnowledgeRelation] = []

    plan = plan_path(nodes, relations, "传输控制协议")

    assert plan.matched is True
    assert plan.target == "TCP协议"
    assert [node.name for node in plan.nodes] == ["TCP协议"]


def test_plan_breaks_cycle_without_looping():
    nodes = [_node("甲"), _node("乙")]
    relations = [
        _rel("甲", "乙", RelationType.PRECEDES),
        _rel("乙", "甲", RelationType.PRECEDES),
    ]

    plan = plan_path(nodes, relations, "乙")

    assert plan.matched is True
    # 成环节点拓扑兜底后仍全部保留，目标置末，不出现死循环
    assert {node.name for node in plan.nodes} == {"甲", "乙"}
    assert plan.nodes[-1].name == "乙"


def test_plan_respects_depth_limit():
    # 八层前驱链：A0 -> A1 -> ... -> A7(目标)，默认深度上限 6 跳
    names = [f"A{i}" for i in range(8)]
    nodes = [_node(name) for name in names]
    relations = [
        _rel(names[i], names[i + 1], RelationType.PRECEDES)
        for i in range(len(names) - 1)
    ]

    plan = plan_path(nodes, relations, "A7")

    assert plan.matched is True
    # 距离超过 6 跳的最远一层（A0）受深度上限截断，不进入路径
    assert "A0" not in {node.name for node in plan.nodes}
    assert "A1" in {node.name for node in plan.nodes}
    assert plan.nodes[-1].name == "A7"


def test_plan_standalone_target_has_no_prerequisites():
    nodes = [_node("独立知识点")]
    relations: list[KnowledgeRelation] = []

    plan = plan_path(nodes, relations, "独立知识点")

    assert plan.matched is True
    assert [node.name for node in plan.nodes] == ["独立知识点"]
    assert plan.edges == []
