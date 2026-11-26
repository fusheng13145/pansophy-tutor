"""图谱本体（Ontology）：实体类型、受控关系词表与属性体系。

本模块为 T1.4 定稿结果，是知识点抽取（T2.2）与图谱入库（T2.3）的共同基线：
- 实体类型对应层级 ``课程 — 章节 — 知识点 — 子知识点``；
- 关系收敛到受控词表，不允许自由短语直接落库；
- 节点 / 关系均携带溯源信息，可回溯到来源文档、章节与文本块。

图谱主数据存于 Neo4j；MySQL 仅保存课程 / 章节等业务元数据，本体通过
``course_ref`` / ``chapter_ref`` 与业务元数据关联。
"""
from enum import Enum

from pydantic import BaseModel, Field


class EntityType(str, Enum):
    """图谱实体类型（层级由上到下）。"""

    COURSE = "COURSE"          # 课程：图谱边界
    CHAPTER = "CHAPTER"        # 章节：教材 / 课件的章节或小节
    CONCEPT = "CONCEPT"        # 知识点：核心概念、原理、方法、协议等
    SUB_CONCEPT = "SUB_CONCEPT"  # 子知识点：知识点下的细分点


class RelationType(str, Enum):
    """受控关系词表（KG-4：包含 / 组成、前驱依赖、同属并列、相关关联）。"""

    CONTAINS = "CONTAINS"    # 包含 / 组成：整体 -> 部分（含层级归属）
    PRECEDES = "PRECEDES"    # 前驱依赖：前置知识 -> 后继知识（有向）
    SIBLING = "SIBLING"      # 同属并列：同级、同位概念（对称边）
    RELATED = "RELATED"      # 相关关联：兜底弱关系


class NodeStatus(str, Enum):
    """节点治理状态：自动抽取为候选，经教师确认后成为正式图谱内容（KG-6）。"""

    CANDIDATE = "CANDIDATE"    # 自动抽取候选，未经确认
    PENDING = "PENDING"        # 待校验
    APPROVED = "APPROVED"      # 已确认，正式图谱内容


# ── 关系归一化词表：原始抽取短语 -> 受控类型 ──────────────────────────────
# 收录蓝本与常见教材表述中的同义 / 近义说法；命中优先级从上到下，未命中兜底 RELATED。
_RELATION_ALIASES: dict[RelationType, list[str]] = {
    RelationType.CONTAINS: [
        "包含", "包括", "组成", "构成", "细分", "分为", "子类", "组成部分",
        "由…组成", "由...组成", "由…构成", "haspart", "partof",
        "include", "contain", "consistof", "subclass",
    ],
    RelationType.PRECEDES: [
        "依赖", "依赖于", "基于", "前提", "前置", "先修", "先决条件", "前置依赖",
        "depends on", "dependson", "prerequisite", "precedes", "before",
    ],
    RelationType.SIBLING: [
        "并列", "同级", "同位", "兄弟", "对等", "并列关系", "平行",
        "parallel", "sibling", "equivalent",
    ],
    RelationType.RELATED: [
        "相关", "关联", "涉及", "有关", "联系",
        "related", "associated", "relevant",
    ],
}

# 强特征关键词优先于弱特征，避免“相关”抢先命中更具体的类型。
_RELATION_PRIORITY: list[RelationType] = [
    RelationType.PRECEDES,
    RelationType.SIBLING,
    RelationType.CONTAINS,
    RelationType.RELATED,
]


def normalize_relation(raw: str | None) -> RelationType:
    """将抽取阶段的自由关系短语归一化到受控词表；无法判定时兜底为 RELATED。"""
    if not raw:
        return RelationType.RELATED
    label = raw.strip().lower().replace(" ", "")
    if not label:
        return RelationType.RELATED

    for rel_type in _RELATION_PRIORITY:
        for alias in _RELATION_ALIASES[rel_type]:
            if alias in label:
                return rel_type
    return RelationType.RELATED


class Provenance(BaseModel):
    """溯源条目：实体 / 关系对应的来源文本，保证可回溯（KG-5）。"""

    doc: str | None = None
    section: str | None = None
    chunk_index: int | None = None
    evidence: str | None = None


class KnowledgeNode(BaseModel):
    """图谱节点。知识点定义作为节点属性，不单独建“定义”关系边。"""

    type: EntityType
    name: str
    definition: str | None = None
    aliases: list[str] = Field(default_factory=list)
    chapter: str | None = None
    order_index: int | None = None
    status: NodeStatus = NodeStatus.CANDIDATE
    course_ref: str | None = None
    chapter_ref: str | None = None
    provenance: Provenance | None = None


class KnowledgeRelation(BaseModel):
    """图谱边。``source`` / ``target`` 为节点标识（入库前为标准名，入库后为节点 ID）。"""

    source: str
    target: str
    type: RelationType
    raw_label: str | None = None
    confidence: float | None = None
    provenance: Provenance | None = None


class KnowledgeGraph(BaseModel):
    """一门课程的图谱产物：节点集 + 关系集，供入库与人工校验消费。"""

    course_ref: str | None = None
    nodes: list[KnowledgeNode] = Field(default_factory=list)
    relations: list[KnowledgeRelation] = Field(default_factory=list)
