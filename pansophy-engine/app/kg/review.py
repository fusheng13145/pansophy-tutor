"""人工校验、实体对齐与修正（T2.4 / KG-6）：候选抽检、状态流转、同义合并、改名与修正留痕。

边界（决策口径）：
- 拒绝候选即删除节点及其关联边，不扩展 ``REJECTED`` 状态枚举；
- 合并时被合并节点的边迁移到主节点后去重，再删除冗余节点，别名并入主节点；
- 图谱只留最近修正痕迹（``updated_at / updated_by``），完整变更流水走后端 OperationLog 审计；
- 本阶段即基于归一化名称 / 别名做自动重复检测并给出合并建议；
- 本模块只提供引擎领域服务与仓储编排，HTTP 端点、后端权限与前端校验界面归 T2.5 / 前端阶段。
"""
from __future__ import annotations

import re
from collections import defaultdict

from pydantic import BaseModel

from app.kg.repository import GraphRepository, WriteSummary, build_repository
from app.kg.path import PathPlan, plan_path
from app.kg.schema import KnowledgeNode, NodeStatus, RelationType


class MergeSuggestion(BaseModel):
    """一条疑似同义 / 重复实体的合并建议；``members`` 含建议保留的 ``primary``。"""

    primary: str
    members: list[str]
    reason: str


class KgValidationError(ValueError):
    """人工维护入口的领域校验失败：端点缺失、自环、重复关系或空标识等。

    与存储不可用异常区分：这是可预期的请求侧错误，路由层据此返回 400，
    不按引擎降级处理。
    """


def _clean(name: str | None) -> str:
    """去除首尾与内部压缩空白；用于节点 / 关系端点标识的比较与落库归一。"""
    return re.sub(r"\s+", " ", (name or "").strip())


def _require_non_empty(value: str | None, field: str) -> str:
    cleaned = _clean(value)
    if not cleaned:
        raise KgValidationError(f"{field}不能为空")
    return cleaned


def _name_key(name: str | None) -> str:
    """名称归一化比较键：去首尾空白、转小写、压缩内部空白（中文无大小写差异）。"""
    return re.sub(r"\s+", "", (name or "").strip().lower())


def find_merge_suggestions(nodes: list[KnowledgeNode]) -> list[MergeSuggestion]:
    """在节点集合中识别归一名称相同或别名相交的疑似重复实体，给出合并建议。

    仅作建议，不自动改写图谱；是否合并由人工确认后经 ``ReviewService.merge`` 执行。
    """
    if not nodes:
        return []

    parent: dict[str, str] = {node.name: node.name for node in nodes}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        root_a, root_b = find(a), find(b)
        if root_a != root_b:
            parent[root_a] = root_b

    # 名称归一一致
    by_name_key: dict[str, list[str]] = defaultdict(list)
    for node in nodes:
        by_name_key[_name_key(node.name)].append(node.name)
    for names in by_name_key.values():
        for other in names[1:]:
            union(names[0], other)

    # 别名相交（含“别名 == 他人名称”的情形）
    by_alias_key: dict[str, set[str]] = defaultdict(set)
    for node in nodes:
        by_alias_key[_name_key(node.name)].add(node.name)
        for alias in node.aliases:
            by_alias_key[_name_key(alias)].add(node.name)
    for members in by_alias_key.values():
        members = list(members)
        for other in members[1:]:
            union(members[0], other)

    clusters: dict[str, list[str]] = defaultdict(list)
    for node in nodes:
        clusters[find(node.name)].append(node.name)

    suggestions: list[MergeSuggestion] = []
    for members in clusters.values():
        if len(members) < 2:
            continue
        ordered = sorted(members)
        primary = min(ordered, key=lambda name: (len(name), name))
        name_keys = [_name_key(name) for name in members]
        reason = "归一名称一致" if len(set(name_keys)) < len(name_keys) else "别名相交"
        suggestions.append(MergeSuggestion(primary=primary, members=ordered, reason=reason))

    suggestions.sort(key=lambda item: (item.primary, item.members))
    return suggestions


class ReviewService:
    """图谱校验领域服务：面向仓储协议注入，便于在测试中替换为内存实现。"""

    def __init__(self, repository: GraphRepository) -> None:
        self._repo = repository

    # ── 抽检列表 ─────────────────────────────────────────────────────────

    def list_nodes(
        self, course_ref: str, *, status: NodeStatus | None = None
    ) -> list[KnowledgeNode]:
        return self._repo.list_nodes(course_ref, status=status)

    def list_relations(self, course_ref: str):
        return self._repo.list_relations(course_ref)

    # ── 状态流转 ─────────────────────────────────────────────────────────

    def approve(self, course_ref: str, name: str, *, by: str | None = None) -> bool:
        """确认候选为正式图谱内容。"""
        return self._repo.set_node_status(
            course_ref, name, NodeStatus.APPROVED, updated_by=by
        )

    def mark_pending(self, course_ref: str, name: str, *, by: str | None = None) -> bool:
        """转入待校验队列。"""
        return self._repo.set_node_status(
            course_ref, name, NodeStatus.PENDING, updated_by=by
        )

    def set_status(self, course_ref: str, name: str, status: NodeStatus, *, by: str | None = None) -> bool:
        """通用状态流转（候选 / 待校验 / 已确认）。"""
        return self._repo.set_node_status(course_ref, name, status, updated_by=by)

    def reject(self, course_ref: str, name: str) -> bool:
        """拒绝候选：删除节点及其关联边（决策①甲）。"""
        return self._repo.delete_node(course_ref, name)

    # ── 属性修正与改名 ────────────────────────────────────────────────────

    def rename(
        self, course_ref: str, name: str, new_name: str, *, by: str | None = None
    ) -> bool:
        return self._repo.rename_node(course_ref, name, new_name, updated_by=by)

    def update(
        self,
        course_ref: str,
        name: str,
        *,
        definition: str | None = None,
        aliases: list[str] | None = None,
        chapter: str | None = None,
        by: str | None = None,
    ) -> bool:
        return self._repo.update_node(
            course_ref, name, definition=definition, aliases=aliases,
            chapter=chapter, updated_by=by,
        )

    # ── 人工补录（CR-2 / CR-6）─────────────────────────────────────────────

    def add_node(self, node: KnowledgeNode) -> KnowledgeNode:
        """手动录入知识点并入库；名称归一去空白后落库。"""
        node.name = _require_non_empty(node.name, "知识点名称")
        self._repo.upsert_node(node)
        return node

    def add_relation(self, course_ref: str, rel: KnowledgeRelation) -> KnowledgeRelation:
        """手动建立知识点间关系并入库。

        人工入口强校验：两端必须是本课程已存在的节点，禁止自环与同端同类型重复；
        抽取编排（``upsert_graph``）仍允许为缺失端点补建候选占位节点。
        """
        source = _require_non_empty(rel.source, "起点知识点")
        target = _require_non_empty(rel.target, "终点知识点")
        if source == target:
            raise KgValidationError("关系不能连接节点自身")

        existing = {_clean(node.name) for node in self._repo.list_nodes(course_ref)}
        if source not in existing:
            raise KgValidationError(f"起点知识点不存在：{source}")
        if target not in existing:
            raise KgValidationError(f"终点知识点不存在：{target}")

        for relation in self._repo.list_relations(course_ref):
            if (_clean(relation.source) == source
                    and _clean(relation.target) == target
                    and relation.type == rel.type):
                raise KgValidationError("该关联关系已存在")

        rel.source = source
        rel.target = target
        self._repo.upsert_relation(rel, course_ref)
        return rel

    # ── 实体对齐合并 ──────────────────────────────────────────────────────

    def merge(
        self,
        course_ref: str,
        primary: str,
        duplicates: list[str],
        *,
        by: str | None = None,
    ) -> WriteSummary:
        """将 ``duplicates`` 并入 ``primary``：别名归并、边迁移去重后删除冗余节点。"""
        return self._repo.merge_nodes(course_ref, primary, duplicates, updated_by=by)

    # ── 关系修正与删除 ────────────────────────────────────────────────────

    def update_relation(
        self,
        course_ref: str,
        source: str,
        target: str,
        *,
        rel_type: RelationType | None = None,
        raw_label: str | None = None,
        by: str | None = None,
    ) -> bool:
        return self._repo.update_relation(
            course_ref, source, target, rel_type=rel_type,
            raw_label=raw_label, updated_by=by,
        )

    def delete_relation(self, course_ref: str, source: str, target: str) -> bool:
        return self._repo.delete_relation(course_ref, source, target)

    # ── 重复检测建议 ──────────────────────────────────────────────────────

    def suggest_merges(self, course_ref: str) -> list[MergeSuggestion]:
        nodes = self._repo.list_nodes(course_ref)
        return find_merge_suggestions(nodes)

    # ── 学习路径规划（T5.4 / LP-1 ~ LP-4）─────────────────────────────────

    def plan_learning_path(self, course_ref: str, target: str) -> PathPlan:
        """沿前驱依赖反查前置知识并拓扑排序；只读，不写图谱。"""
        nodes = self._repo.list_nodes(course_ref)
        relations = self._repo.list_relations(course_ref)
        return plan_path(nodes, relations, target)


def build_review_service() -> ReviewService:
    """按默认装配图谱仓储的校验服务。"""
    return ReviewService(build_repository())
