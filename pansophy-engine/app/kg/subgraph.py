"""图谱子图与目录端点（展示层）：服务端抽样、章节邻域与分页窗口。

展示层不再把整本教材的 2,726 个节点 / 4,191 条边一次性推给浏览器。本模块按
``overview`` / ``chapter`` / ``browse`` 三种模式返回受限子图，另提供树目录所需的
章 / 节计数与每节代表知识点；所有计算在引擎侧完成，前端只渲染返回的这一页。
"""
from __future__ import annotations

import re
from collections import defaultdict, deque

from app.kg.repository import GraphRepository
from app.kg.review import KgValidationError
from app.kg.schema import KnowledgeNode, KnowledgeRelation

CHAPTER_TITLES: dict[str, str] = {
    "0": "前言",
    "1": "第1章 概述",
    "2": "第2章 物理层",
    "3": "第3章 数据链路层",
    "4": "第4章 网络层",
    "5": "第5章 传输层",
    "6": "第6章 应用层",
    "7": "第7章 网络安全",
    "8": "第8章 互联网上的音频/视频服务",
    "9": "第9章 无线网络和移动网络",
    "A": "附录A 部分习题的解答",
    "B": "附录B 英文缩写词",
    "C": "附录C 参考文献与网址",
}
CHAPTER_ORDER = {code: index for index, code in enumerate(["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "A", "B", "C"])}
SUPPORTED_MODES = {"overview", "chapter", "browse"}


def normalize_label(raw: str | None) -> str:
    text = re.sub(r"\s+", " ", (raw or "").strip())
    # PDF 抽取常在汉字之间插空格（“移 动IP”），这里只清理汉字之间的空白。
    return re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", text)


def chapter_code_of(raw: str | None) -> str | None:
    """把 `4.2.2 IP地址` / `计算机网络_第4章.txt` / `附录A` 归到章编码。"""
    value = normalize_label(raw)
    if not value:
        return None
    match = re.search(r"第\s*(\d+)\s*章", value)
    if match:
        return str(int(match.group(1)))
    match = re.match(r"^(\d+)\s*[.．、]", value)
    if match:
        return str(int(match.group(1)))
    match = re.search(r"附录\s*([A-Ca-c])", value)
    if match:
        return match.group(1).upper()
    if "前言" in value:
        return "0"
    # 无法归一的自定义章节保留原值，至少仍能形成独立目录分支。
    return value[:32] or None


def chapter_name_of(code: str | None) -> str:
    if code is None:
        return "未归类"
    return CHAPTER_TITLES.get(code, code)


def chapter_rank(code: str | None) -> int:
    if code is None:
        return 999
    return CHAPTER_ORDER.get(code, 100)


def section_label_of(node: KnowledgeNode) -> str:
    prov = node.provenance
    raw = node.chapter or (prov.section if prov else None) or (prov.doc if prov else None)
    return normalize_label(raw) or "未分节"


def section_sort_key(name: str) -> tuple:
    match = re.search(r"\d+(?:\.\d+)*", name)
    if not match:
        return (999, name)
    return (0, tuple(int(part) for part in match.group(0).split(".")), name)


def chapter_of(node: KnowledgeNode) -> str | None:
    prov = node.provenance
    return (
        chapter_code_of(node.chapter)
        or chapter_code_of(prov.section if prov else None)
        or chapter_code_of(prov.doc if prov else None)
    )


def _node_dict(node: KnowledgeNode, degree: dict[str, int]) -> dict:
    data = node.model_dump(mode="json")
    data["degree"] = degree.get(node.name, 0)
    return data


def _degree_map(relations: list[KnowledgeRelation]) -> dict[str, int]:
    degree: dict[str, int] = defaultdict(int)
    for relation in relations:
        degree[relation.source] += 1
        degree[relation.target] += 1
    return dict(degree)


def _relations_between(
    relations: list[KnowledgeRelation], names: set[str]
) -> list[KnowledgeRelation]:
    if not names:
        return []
    return [
        relation for relation in relations
        if relation.source in names and relation.target in names
    ]


def _relation_type_counts(relations: list[KnowledgeRelation]) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for relation in relations:
        counts[relation.type.value] += 1
    return dict(counts)


def _global_meta(
    nodes: list[KnowledgeNode], relations: list[KnowledgeRelation]
) -> dict:
    return {
        "totalNodes": len(nodes),
        "totalRelations": len(relations),
        "relationTypeCounts": _relation_type_counts(relations),
    }


def _node_scope(nodes: list[KnowledgeNode], chapter: str | None) -> list[KnowledgeNode]:
    if not chapter:
        return nodes
    return [node for node in nodes if chapter_of(node) == chapter]


def _catalog(nodes: list[KnowledgeNode], relations: list[KnowledgeRelation],
             max_samples: int = 4) -> dict:
    degree = _degree_map(relations)
    chapter_nodes: dict[str, list[KnowledgeNode]] = defaultdict(list)
    sections: dict[tuple[str, str], list[KnowledgeNode]] = defaultdict(list)
    for node in nodes:
        code = chapter_of(node) or "unknown"
        chapter_nodes[code].append(node)
        sections[(code, section_label_of(node))].append(node)

    chapters = []
    codes = sorted(chapter_nodes.keys(), key=lambda code: (chapter_rank(code), code))
    for code in codes:
        chapter_name = chapter_name_of(code)
        section_items = []
        for (section_code, section_name), bucket in sections.items():
            if section_code != code:
                continue
            ordered = sorted(
                bucket,
                key=lambda node: (-degree.get(node.name, 0), node.name),
            )
            section_items.append({
                "name": section_name,
                "knowledgeCount": len(bucket),
                # 目录只画树，不需要节点的定义 / 溯源等完整字段，避免目录响应接近全量。
                "samples": [
                    {"name": node.name, "type": node.type.value}
                    for node in ordered[:max_samples]
                ],
            })
        section_items.sort(key=lambda item: section_sort_key(item["name"]))
        chapters.append({
            "code": code,
            "name": chapter_name,
            "knowledgeCount": len(chapter_nodes[code]),
            "sections": section_items,
        })

    return {
        "chapters": chapters,
        "totalNodes": len(nodes),
        "totalRelations": len(relations),
        "relationTypeCounts": _relation_type_counts(relations),
    }


def _overview(nodes: list[KnowledgeNode], relations: list[KnowledgeRelation],
              chapter: str | None, limit: int) -> dict:
    scoped = _node_scope(nodes, chapter)
    degree = _degree_map(relations)
    by_chapter_sections: dict[str, dict[str, list[KnowledgeNode]]] = defaultdict(lambda: defaultdict(list))
    for node in scoped:
        code = chapter_of(node) or "unknown"
        by_chapter_sections[code][section_label_of(node)].append(node)

    # 每个节先选一个最高度数代表，再按章轮转取，保证 120 个名额覆盖各章而非只填第 1 章。
    candidates: dict[str, list[KnowledgeNode]] = {}
    for code, section_map in by_chapter_sections.items():
        pool = []
        for bucket in section_map.values():
            ordered = sorted(bucket, key=lambda node: (-degree.get(node.name, 0), node.name))
            if ordered:
                pool.append(ordered[0])
        pool.sort(key=lambda node: section_sort_key(section_label_of(node)))
        candidates[code] = pool

    picked: list[KnowledgeNode] = []
    codes = sorted(candidates.keys(), key=lambda code: (chapter_rank(code), code))
    while len(picked) < limit and any(candidates.get(code) for code in codes):
        for code in codes:
            pool = candidates.get(code)
            if pool and len(picked) < limit:
                picked.append(pool.pop(0))

    names = {node.name for node in picked}
    return {
        "mode": "overview",
        "chapter": chapter,
        "chapterName": chapter_name_of(chapter),
        "nodes": [_node_dict(node, degree) for node in picked],
        "relations": [relation.model_dump(mode="json") for relation in _relations_between(relations, names)],
        "scopeNodes": len(scoped),
        "sampled": True,
        "hasMore": False,
        **_global_meta(nodes, relations),
    }


def _chapter_graph(nodes: list[KnowledgeNode], relations: list[KnowledgeRelation],
                   chapter: str, anchor: str | None, limit: int) -> dict:
    scoped = _node_scope(nodes, chapter)
    if not scoped:
        raise KgValidationError(f"章节不存在或没有知识点：{chapter}")
    degree = _degree_map(relations)
    by_name = {node.name: node for node in scoped}

    adjacency: dict[str, set[str]] = defaultdict(set)
    local_degree: dict[str, int] = defaultdict(int)
    for relation in relations:
        if relation.source in by_name and relation.target in by_name:
            adjacency[relation.source].add(relation.target)
            adjacency[relation.target].add(relation.source)
            local_degree[relation.source] += 1
            local_degree[relation.target] += 1

    # 章节图以“章内连接最密”的节点为中心；只看全局度数容易选中跨章枢纽，
    # 导致章内邻域过小甚至只剩中心一个点。
    def rank(name: str) -> tuple[int, int, str]:
        return (-local_degree.get(name, 0), -degree.get(name, 0), name)

    center = anchor if anchor in by_name else min(
        scoped, key=lambda node: rank(node.name)
    ).name

    picked_names = [center]
    seen = {center}
    # 先铺满一跳邻居，保证中心结构完整；不足再补二跳，形成连通的局部关系网。
    first_hop = sorted(
        adjacency.get(center, set()) - seen,
        key=rank,
    )
    for name in first_hop:
        if len(picked_names) >= limit:
            break
        picked_names.append(name)
        seen.add(name)

    second_hop = sorted(
        (neighbor for name in first_hop for neighbor in adjacency.get(name, set()) if neighbor not in seen),
        key=rank,
    )
    for name in second_hop:
        if len(picked_names) >= limit:
            break
        picked_names.append(name)
        seen.add(name)

    # 教材图谱存在大量孤立/弱连接节点；邻域不足预算时用章内高连接节点补齐，
    # 让章节视图保持稳定的可读规模，而不是退化成寥寥几个点。
    if len(picked_names) < limit:
        for item in sorted(scoped, key=lambda node: rank(node.name)):
            if len(picked_names) >= limit:
                break
            if item.name not in seen:
                picked_names.append(item.name)
                seen.add(item.name)

    picked = [by_name[name] for name in picked_names if name in by_name]
    names = set(picked_names)
    return {
        "mode": "chapter",
        "chapter": chapter,
        "chapterName": chapter_name_of(chapter),
        "anchor": center,
        "nodes": [_node_dict(node, degree) for node in picked],
        "relations": [relation.model_dump(mode="json") for relation in _relations_between(relations, names)],
        "scopeNodes": len(scoped),
        "sampled": len(picked) < len(scoped),
        "hasMore": False,
        **_global_meta(nodes, relations),
    }


def _browse(nodes: list[KnowledgeNode], relations: list[KnowledgeRelation],
            chapter: str | None, page: int, page_size: int) -> dict:
    scoped = _node_scope(nodes, chapter)
    ordered = sorted(scoped, key=lambda node: (node.order_index is None, node.order_index or 0, node.name))
    total = len(ordered)
    page = max(1, page)
    page_size = max(20, min(200, page_size))
    start = (page - 1) * page_size
    picked = ordered[start:start + page_size]
    names = {node.name for node in picked}
    degree = _degree_map(relations)
    return {
        "mode": "browse",
        "chapter": chapter,
        "chapterName": chapter_name_of(chapter),
        "page": page,
        "pageSize": page_size,
        "pageCount": max(1, (total + page_size - 1) // page_size),
        "nodes": [_node_dict(node, degree) for node in picked],
        "relations": [relation.model_dump(mode="json") for relation in _relations_between(relations, names)],
        "scopeNodes": total,
        "sampled": False,
        "hasMore": start + len(picked) < total,
        **_global_meta(nodes, relations),
    }


class SubgraphService:
    """面向 ``GraphRepository`` 的展示层服务，所有输出都是可 JSON 化的 dict。"""

    def __init__(self, repository: GraphRepository) -> None:
        self._repo = repository

    def catalog(self, course_ref: str, *, chapter: str | None = None,
                max_samples: int = 4) -> dict:
        nodes = self._repo.list_nodes(course_ref)
        relations = self._repo.list_relations(course_ref)
        if chapter:
            nodes = _node_scope(nodes, chapter)
        result = _catalog(nodes, relations, max_samples=max(0, min(8, max_samples)))
        result["chapter"] = chapter
        result["chapterName"] = chapter_name_of(chapter)
        result["relationTypeCounts"] = _relation_type_counts(relations)
        return result

    def subgraph(self, course_ref: str, *, mode: str = "overview",
                 chapter: str | None = None, page: int = 1,
                 page_size: int = 80, anchor: str | None = None) -> dict:
        if mode not in SUPPORTED_MODES:
            raise KgValidationError(f"不支持的子图模式：{mode}")
        nodes = self._repo.list_nodes(course_ref)
        relations = self._repo.list_relations(course_ref)
        if not nodes:
            return {
                "mode": mode, "chapter": chapter, "chapterName": chapter_name_of(chapter),
                "page": page, "pageSize": page_size, "pageCount": 1,
                "nodes": [], "relations": [], "scopeNodes": 0, "sampled": False,
                "hasMore": False, "totalNodes": 0, "totalRelations": 0,
                "relationTypeCounts": {},
            }
        if mode == "overview":
            return _overview(nodes, relations, chapter, max(20, min(200, page_size or 120)))
        if mode == "chapter":
            if not chapter:
                raise KgValidationError("章节图谱必须指定 chapter")
            return _chapter_graph(nodes, relations, chapter, anchor, max(1, min(120, page_size or 70)))
        return _browse(nodes, relations, chapter, page, page_size)


def build_subgraph_service() -> SubgraphService:
    from app.kg.repository import build_repository
    return SubgraphService(build_repository())
