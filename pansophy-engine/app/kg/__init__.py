"""知识图谱域：本体 Schema、抽取候选与图谱入库。"""
from .schema import (
    EntityType,
    KnowledgeGraph,
    KnowledgeNode,
    KnowledgeRelation,
    NodeStatus,
    Provenance,
    RelationType,
    normalize_relation,
)

__all__ = [
    "EntityType",
    "KnowledgeGraph",
    "KnowledgeNode",
    "KnowledgeRelation",
    "NodeStatus",
    "Provenance",
    "RelationType",
    "normalize_relation",
]
