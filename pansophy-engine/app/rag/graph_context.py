"""图谱增强上下文（T3.3 / QA-3）：查询对齐图谱实体，并入单跳相邻节点与关系。

口径（需求 §5.4.4 图谱增强）：
- 将问题与图谱节点按标准名 / 别名对齐；
- 首版只做单跳相邻实体增强，沿关系链的多跳推理属 QA-10 演进项；
- 图谱存储不可用时降级为纯文本检索：返回空上下文并标记 ``degraded``，不向问答链路抛错。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.kg.repository import GraphRepository, GraphStoreUnavailableError
from app.kg.schema import KnowledgeNode, KnowledgeRelation, RelationType


@dataclass
class GraphContext:
    """一次查询对齐到的图谱子图：命中实体、单跳邻居与关联关系。"""

    matched: list[KnowledgeNode] = field(default_factory=list)
    neighbors: list[KnowledgeNode] = field(default_factory=list)
    relations: list[KnowledgeRelation] = field(default_factory=list)
    degraded: bool = False

    @property
    def is_empty(self) -> bool:
        return not self.matched and not self.relations


# 命中知识点纳入上下文的数量上限（对齐蓝本证据限量口径）。
MAX_MATCHED_POINTS = 5
# 前置（前驱）关系纳入上下文的数量上限。
MAX_PREREQUISITE_RELATIONS = 3
# 其余单跳关系纳入上下文的数量上限。
MAX_GRAPH_RELATIONS = 10


def _normalize(text: str | None) -> str:
    return (text or "").strip().lower()


def _term_hit(term: str, query: str) -> bool:
    """归一化后双向包含匹配；过短（单字符）术语不参与，避免误命中。"""
    term = _normalize(term)
    if len(term) < 2:
        return False
    return term in query or query in term


def match_nodes(query: str, nodes: list[KnowledgeNode]) -> list[KnowledgeNode]:
    """按节点标准名或别名与查询词对齐；命中去重，保持节点表原顺序。"""
    q = _normalize(query)
    if not q:
        return []
    matched: list[KnowledgeNode] = []
    seen: set[str] = set()
    for node in nodes:
        names = [node.name, *node.aliases]
        if any(_term_hit(name, q) for name in names):
            if node.name not in seen:
                matched.append(node)
                seen.add(node.name)
    return matched[:MAX_MATCHED_POINTS]


class GraphContextBuilder:
    """从图谱仓储读取节点 / 关系，组装查询相关的单跳子图上下文。"""

    def __init__(self, repository: GraphRepository) -> None:
        self._repository = repository

    def build(self, query: str, course_ref: str) -> GraphContext:
        try:
            nodes = self._repository.list_nodes(course_ref)
            relations = self._repository.list_relations(course_ref)
        except GraphStoreUnavailableError:
            return GraphContext(degraded=True)

        matched = match_nodes(query, nodes)
        matched_names = {node.name for node in matched}

        hop_relations = [
            rel for rel in relations
            if rel.source in matched_names or rel.target in matched_names
        ]
        # 前驱关系单独限量；其余单跳关系并入上下文，避免子图膨胀。
        prerequisites = [rel for rel in hop_relations if rel.type == RelationType.PRECEDES]
        others = [rel for rel in hop_relations if rel.type != RelationType.PRECEDES]
        hop_relations = (
            prerequisites[:MAX_PREREQUISITE_RELATIONS] + others[:MAX_GRAPH_RELATIONS]
        )

        neighbor_names = {rel.source for rel in hop_relations}
        neighbor_names |= {rel.target for rel in hop_relations}
        neighbor_names -= matched_names

        by_name = {node.name: node for node in nodes}
        neighbors = [by_name[name] for name in neighbor_names if name in by_name]

        return GraphContext(
            matched=matched,
            neighbors=neighbors,
            relations=hop_relations,
        )
