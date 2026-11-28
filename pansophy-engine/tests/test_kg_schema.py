"""T1.4 图谱本体 Schema 与受控词表测试。"""
import pytest
from pydantic import ValidationError

from app.kg import (
    EntityType,
    KnowledgeNode,
    KnowledgeRelation,
    NodeStatus,
    Provenance,
    RelationType,
    normalize_relation,
)


# ── 词表完整性 ────────────────────────────────────────────────────────


def test_entity_types_match_hierarchy():
    assert [t.value for t in EntityType] == [
        "COURSE",
        "CHAPTER",
        "CONCEPT",
        "SUB_CONCEPT",
    ]


def test_relation_types_match_controlled_vocabulary():
    assert [t.value for t in RelationType] == [
        "CONTAINS",
        "INCLUDES",
        "IS_A",
        "BELONGS_TO",
        "USED_FOR",
        "PRECEDES",
        "SIBLING",
        "RELATED",
    ]


def test_node_statuses():
    assert [s.value for s in NodeStatus] == ["CANDIDATE", "PENDING", "APPROVED"]


# ── 关系归一化 ───────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("包含", RelationType.CONTAINS),
        ("包括", RelationType.INCLUDES),
        ("由…组成", RelationType.CONTAINS),
        ("是", RelationType.IS_A),
        ("是一种", RelationType.IS_A),
        ("属于", RelationType.BELONGS_TO),
        ("归属于", RelationType.BELONGS_TO),
        ("用于", RelationType.USED_FOR),
        ("用来", RelationType.USED_FOR),
        ("依赖", RelationType.PRECEDES),
        ("前置依赖", RelationType.PRECEDES),
        ("基于", RelationType.PRECEDES),
        ("并列", RelationType.SIBLING),
        ("同级", RelationType.SIBLING),
        ("相关", RelationType.RELATED),
        ("涉及", RelationType.RELATED),
        ("depends on", RelationType.PRECEDES),
        ("includes", RelationType.INCLUDES),
    ],
)
def test_normalize_relation_maps_aliases(raw, expected):
    assert normalize_relation(raw) == expected


def test_normalize_relation_prefers_specific_over_weak():
    # “前置依赖”同时含“依赖”，应归 PRECEDES 而非兜底 RELATED。
    assert normalize_relation("前置依赖") == RelationType.PRECEDES


def test_normalize_relation_falls_back_to_related():
    assert normalize_relation(None) == RelationType.RELATED
    assert normalize_relation("   ") == RelationType.RELATED
    assert normalize_relation("某种说不清的联系") == RelationType.RELATED


# ── 模型校验 ─────────────────────────────────────────────────────────


def test_node_defaults_to_candidate_with_provenance():
    node = KnowledgeNode(
        type=EntityType.CONCEPT,
        name="TCP协议",
        definition="面向连接的可靠传输协议",
        provenance=Provenance(doc="教材.pdf", section="3.3", chunk_index=12, evidence="TCP 提供可靠传输"),
    )
    assert node.status == NodeStatus.CANDIDATE
    assert node.definition == "面向连接的可靠传输协议"
    assert node.provenance.chunk_index == 12


def test_relation_records_raw_label_and_confidence():
    rel = KnowledgeRelation(
        source="物理层",
        target="数据链路层",
        type=normalize_relation("包括"),
        raw_label="包括",
        confidence=0.82,
    )
    assert rel.type == RelationType.INCLUDES
    assert rel.raw_label == "包括"


def test_relation_rejects_unknown_type():
    with pytest.raises(ValidationError):
        KnowledgeRelation(source="a", target="b", type="NOT_A_REAL_TYPE")
