"""学习路径规划（T5.4 / LP-1 ~ LP-4）：沿前驱依赖反查前置知识并拓扑排序。

口径（需求 §5.6）：
- ``PRECEDES`` 边方向为 ``source(前置) -> target(后继)``；反查目标的前置，即
  ``rel.target == 当前节点`` 时的 ``rel.source``；
- 反向 BFS 收集可达前置，深度上限 :data:`MAX_DEPTH`，访问集合防环，不生成过长路径；
- 前置集 ∪ 目标节点按 ``PRECEDES`` 做 Kahn 拓扑排序，由基础到进阶，目标节点置末；
  环上剩余节点按名称兜底追加，不丢节点；
- 仅依据图谱中真实存在的节点与关系；目标未对齐到实体时返回 ``matched=False``，
  不编造路径。CONTAINS / SIBLING / RELATED 不参与前驱拓扑，章节归属由节点
  ``chapter`` 属性体现。
"""
from __future__ import annotations

from collections import deque

from pydantic import BaseModel, Field

from app.kg.schema import KnowledgeNode, KnowledgeRelation, RelationType

#: 前驱反查最大深度，避免路径过长或沿环无限展开。
MAX_DEPTH = 6


def _norm(text: str | None) -> str:
    """名称归一化：去首尾与内部空白、转小写，用于对齐比较。"""
    return "".join((text or "").strip().lower().split())


def _match_target(target: str, nodes: list[KnowledgeNode]) -> KnowledgeNode | None:
    """按标准名精确对齐，其次按别名精确对齐；不做模糊包含，避免误命中。"""
    q = _norm(target)
    if not q:
        return None
    for node in nodes:
        if _norm(node.name) == q:
            return node
    for node in nodes:
        if any(_norm(alias) == q for alias in node.aliases):
            return node
    return None


class PathPlan(BaseModel):
    """一次路径规划结果：有序节点、路径上的前驱边与反查深度。"""

    matched: bool
    target: str | None = None
    nodes: list[KnowledgeNode] = Field(default_factory=list)
    edges: list[KnowledgeRelation] = Field(default_factory=list)
    depth: int = 0
    message: str | None = None


def plan_path(
    nodes: list[KnowledgeNode],
    relations: list[KnowledgeRelation],
    target_name: str,
    *,
    max_depth: int = MAX_DEPTH,
) -> PathPlan:
    """从目标知识点沿前驱依赖反查前置知识，输出由基础到进阶的有序学习路径。"""
    target = _match_target(target_name, nodes)
    if target is None:
        return PathPlan(matched=False, message="未在图谱中找到目标知识点")

    by_name = {node.name: node for node in nodes}

    # 前驱映射：当前节点 -> 其前置节点（PRECEDES: pred -> current）。
    predecessors: dict[str, list[tuple[str, KnowledgeRelation]]] = {}
    for rel in relations:
        if rel.type != RelationType.PRECEDES:
            continue
        predecessors.setdefault(rel.target, []).append((rel.source, rel))

    # 反向 BFS 收集可达前置；访问集合防环，深度受限。
    visited = {target.name}
    queue: deque[tuple[str, int]] = deque([(target.name, 0)])
    prerequisites: set[str] = set()
    path_edges: list[KnowledgeRelation] = []
    edge_seen: set[tuple[str, str, str]] = set()
    max_hit = 0

    while queue:
        current, depth = queue.popleft()
        for pred, rel in predecessors.get(current, []):
            if pred not in by_name:
                continue
            edge_key = (rel.source, rel.target, rel.type.value)
            if edge_key not in edge_seen:
                edge_seen.add(edge_key)
                path_edges.append(rel)
            if pred in visited:
                continue
            if depth + 1 > max_depth:
                continue
            visited.add(pred)
            prerequisites.add(pred)
            max_hit = max(max_hit, depth + 1)
            queue.append((pred, depth + 1))

    involved = prerequisites | {target.name}

    # 仅在参与节点之间统计 PRECEDES 入度，做 Kahn 拓扑排序。
    indegree = {name: 0 for name in involved}
    adjacency: dict[str, list[str]] = {name: [] for name in involved}
    for rel in relations:
        if rel.type != RelationType.PRECEDES:
            continue
        if rel.source in involved and rel.target in involved:
            adjacency[rel.source].append(rel.target)
            indegree[rel.target] += 1

    ready = deque(sorted(name for name in involved if indegree[name] == 0))
    order: list[str] = []
    while ready:
        current = ready.popleft()
        order.append(current)
        for nxt in sorted(adjacency[current]):
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                ready.append(nxt)

    # 成环节点拓扑无法排空，按名称兜底追加，保证节点不丢失。
    leftover = sorted(name for name in involved if name not in order)
    order.extend(leftover)

    # 目标节点固定位于路径末尾（进阶终点）。
    if target.name in order:
        order.remove(target.name)
        order.append(target.name)

    ordered_nodes = [by_name[name] for name in order if name in by_name]
    final_names = set(order)
    final_edges = [
        rel for rel in path_edges
        if rel.source in final_names and rel.target in final_names
    ]

    return PathPlan(
        matched=True,
        target=target.name,
        nodes=ordered_nodes,
        edges=final_edges,
        depth=max_hit,
    )
