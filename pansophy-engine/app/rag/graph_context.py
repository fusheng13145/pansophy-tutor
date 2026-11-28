"""图谱增强上下文（T3.3 / QA-3）：查询对齐图谱实体，并入单跳相邻节点与关系。

口径（需求 §5.4.4 图谱增强）：
- 将问题与图谱节点按标准名 / 别名对齐；
- 首版只做单跳相邻实体增强，沿关系链的多跳推理属 QA-10 演进项；
- 图谱存储不可用时降级为纯文本检索：返回空上下文并标记 ``degraded``，不向问答链路抛错。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import jieba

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


_PUNCT = re.compile(r"[\s，。、；：！？“”‘’（）()\[\]{}.,;:!?/\\\-_]+")
# 过泛的“节点名”不能因为一个短词命中就进入上下文；仍保留“计算机网络”“网络协议”等复合词。
_GENERIC_NAMES = {"网络", "协议", "计算机", "数据", "互联网", "通信"}
# 仅在分词重合时不计分的通用词；完整节点名仍可通过“全名出现在问题中”命中。
_STOP_TERMS = _GENERIC_NAMES | {"特点", "作用", "工作", "如何", "什么", "哪些", "课程"}
_MIN_MATCH_SCORE = 2.0


def _normalize(text: str | None) -> str:
    return _PUNCT.sub("", (text or "").strip().lower())


def _terms(text: str) -> set[str]:
    return {token for token in jieba.lcut(_normalize(text)) if len(token) >= 2}


def _term_hit(term: str, query: str) -> bool:
    """保留兼容接口：归一化后双向包含匹配；过短（单字符）术语不参与。"""
    term = _normalize(term)
    return len(term) >= 2 and (term in query or query in term)


def _match_score(node: KnowledgeNode, query: str, query_terms: set[str]) -> float:
    """节点与问题的可解释对齐分：全名命中 > 别名命中 > 分词重合；泛词降权。"""
    q = _normalize(query)
    names = [(node.name, 1.0), *[(alias, 0.8) for alias in node.aliases]]
    best = 0.0
    for raw, factor in names:
        name = _normalize(raw)
        if len(name) < 2:
            continue
        score = 0.0
        if name in q:
            # 完整名称出现在问题里，长度越长信息量越大（上限 2 分）。
            score = 5.0 + min(len(name), 10) / 10 * 2.0
        elif q in name:
            score = 3.0
        overlap = len((_terms(raw) & query_terms) - _STOP_TERMS)
        score += overlap * 2.0
        if name in _GENERIC_NAMES and len(query_terms) > 1:
            score -= 6.0
        best = max(best, score * factor)
    return best


def match_nodes(query: str, nodes: list[KnowledgeNode]) -> list[KnowledgeNode]:
    """按全名 / 别名 / 分词重合打分对齐，取分数最高且过阈值的节点。

    相比“双向子串相加后按表顺序取前 5”，本实现能优先命中完整术语，并把“网络 / 协议”
    这类泛词压下去；不调用模型，模型不可用时图谱增强仍可用。
    """
    q = _normalize(query)
    if not q:
        return []
    query_terms = _terms(query)
    scored: list[tuple[float, int, KnowledgeNode]] = []
    for order, node in enumerate(nodes):
        score = _match_score(node, query, query_terms)
        if score >= _MIN_MATCH_SCORE:
            scored.append((score, order, node))
    scored.sort(key=lambda item: (-item[0], item[1]))
    matched: list[KnowledgeNode] = []
    seen: set[str] = set()
    for _, _, node in scored:
        if node.name not in seen:
            matched.append(node)
            seen.add(node.name)
        if len(matched) >= MAX_MATCHED_POINTS:
            break
    return matched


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
