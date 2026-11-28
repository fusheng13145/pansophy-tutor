"""知识点抽取（T2.2 / KG-3）：从解析分块识别候选概念节点与候选关系，挂溯源，不入库。

产物一律为候选（``NodeStatus.CANDIDATE``），经 T2.4 教师确认后才进入正式图谱
（KG-6）；本模块不写 Neo4j，持久化留 T2.3。

抽取编排：按章节聚合送模型，章节文本超字符上限时按字符上限分批；单段解析失败
跳过该段、不阻断整体；对话模型不可达属系统性故障，向上抛
:class:`LlmUnavailableError`，由上层按降级语义处理。
"""
from __future__ import annotations

import json
import re

from app.config import settings
from app.ingest.models import ParsedDocument, TextChunk
from app.kg.llm import LlmClient, build_llm_client
from app.kg.schema import (
    EntityType,
    KnowledgeGraph,
    KnowledgeNode,
    KnowledgeRelation,
    NodeStatus,
    Provenance,
    RelationType,
    normalize_relation,
)

# 泛化 / 非知识对象词：不作为知识点实体（蓝本黑名单思路的精简首版）
_STOP_NAMES = {
    "内容", "问题", "过程", "本文", "本章", "章节", "目录", "页码", "作者", "读者",
    "示例", "例子", "方法", "步骤", "方面", "部分", "情况", "基本", "主要",
}
_NAME_MAX_LEN = 20
_EVIDENCE_MAX = 120

_SYSTEM_PROMPT = (
    "你是课程知识图谱抽取助手，只输出符合契约的 JSON，不解释、不使用 Markdown 代码块。"
)


def _clean_name(raw: object) -> str:
    """清洗实体 / 关系端点：去首尾引号标点与多余空白。"""
    if raw is None:
        return ""
    name = str(raw).strip().strip("《》\"'“”‘’，。、；：:（）()[]{}")
    return re.sub(r"\s+", " ", name)


def _is_valid_name(name: str) -> bool:
    if not name or len(name) > _NAME_MAX_LEN:
        return False
    return name not in _STOP_NAMES


def _parse_payload(text: str) -> dict:
    """解析模型输出：先整体 JSON，失败再正则截取首个 JSON 对象；均失败返回空 dict。"""
    if not text:
        return {}
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {}
    except ValueError:
        pass
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return {}
    try:
        parsed = json.loads(match.group())
        return parsed if isinstance(parsed, dict) else {}
    except ValueError:
        return {}


def _build_messages(section: str | None, text: str) -> list[dict]:
    user_prompt = f"""请从以下课程文本中抽取核心知识点（概念、原理、方法、协议、组件等）及其相互关系。

要求：
1. 实体必须是术语、概念、协议、算法、组件等明确知识对象，不能是完整句子；
2. 忽略目录页码、作者/读者、泛化的“内容/问题/过程”等词；
3. 关系只能从以下标签中选择，并保持方向：
   包含（整体→部分）、包括（集合→成员/枚举项）、是（个体/别名→类别/定义）、
   属于（成员→类别/整体）、用于（方法/工具→目的/场景）、前驱依赖（前置知识→后继知识）、
   并列（同级概念）、相关（无法归入以上类型时）；
4. 只输出 JSON，格式：
{{"concepts": [{{"name": "知识点", "definition": "简明定义，可空", "aliases": ["别名，可空"]}}],
 "triples": [["实体1", "关系", "实体2"]]}}

章节：{section or "未标注"}
文本：
{text[:settings.extract_max_chars]}
"""
    return [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]


class KnowledgeExtractor:
    """从解析文档抽取候选图谱产物；依赖可插拔 :class:`LlmClient`。"""

    def __init__(
        self,
        llm: LlmClient,
        *,
        max_chars: int | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> None:
        self._llm = llm
        self._max_chars = max_chars or settings.extract_max_chars
        self._temperature = temperature if temperature is not None else settings.llm_temperature
        self._max_tokens = max_tokens if max_tokens is not None else settings.llm_max_tokens

    def extract_document(
        self,
        doc: ParsedDocument,
        *,
        course_ref: str | None = None,
        chapter_ref: str | None = None,
    ) -> KnowledgeGraph:
        """抽取整份文档，返回候选节点集与候选关系集（不入库）。"""
        graph = KnowledgeGraph(course_ref=course_ref)
        if not doc.chunks:
            return graph

        groups: dict[str | None, list[TextChunk]] = {}
        for chunk in doc.chunks:
            groups.setdefault(chunk.section, []).append(chunk)

        for section, chunks in groups.items():
            merged = "\n".join(chunk.content for chunk in chunks)
            if len(merged) <= self._max_chars:
                self._extract_group(section, chunks, doc.doc_name, course_ref, chapter_ref, graph)
                continue
            # 章节过长按字符上限分批送模型，避免整章塞不进上下文，也避免逐块调用造成
            # 大量重复请求（整本教材逐块抽取会把一次建图拉长到数小时）。
            batch: list[TextChunk] = []
            batch_chars = 0
            for chunk in chunks:
                chunk_len = len(chunk.content) + 1
                if batch and batch_chars + chunk_len > self._max_chars:
                    self._extract_group(
                        section, batch, doc.doc_name, course_ref, chapter_ref, graph
                    )
                    batch = []
                    batch_chars = 0
                batch.append(chunk)
                batch_chars += chunk_len
            if batch:
                self._extract_group(
                    section, batch, doc.doc_name, course_ref, chapter_ref, graph
                )

        self._dedupe(graph)
        return graph

    def _extract_group(
        self,
        section: str | None,
        chunks: list[TextChunk],
        doc_name: str,
        course_ref: str | None,
        chapter_ref: str | None,
        graph: KnowledgeGraph,
    ) -> None:
        text = "\n".join(chunk.content for chunk in chunks)
        raw = self._llm.chat(
            _build_messages(section, text),
            temperature=self._temperature,
            max_tokens=self._max_tokens,
        )
        payload = _parse_payload(raw)
        first = chunks[0]
        provenance = Provenance(
            doc=doc_name,
            section=section,
            chunk_index=first.index,
            evidence=text[:_EVIDENCE_MAX],
        )

        for item in payload.get("concepts") or []:
            if not isinstance(item, dict):
                continue
            name = _clean_name(item.get("name"))
            if not _is_valid_name(name):
                continue
            definition = _clean_name(item.get("definition")) or None
            aliases = [_clean_name(a) for a in (item.get("aliases") or []) if _clean_name(a)]
            graph.nodes.append(
                KnowledgeNode(
                    type=EntityType.CONCEPT,
                    name=name,
                    definition=definition,
                    aliases=aliases,
                    chapter=section,
                    order_index=first.index,
                    status=NodeStatus.CANDIDATE,
                    course_ref=course_ref,
                    chapter_ref=chapter_ref,
                    provenance=provenance,
                )
            )

        for triple in payload.get("triples") or []:
            if not isinstance(triple, list) or len(triple) != 3:
                continue
            source, relation, target = (_clean_name(part) for part in triple)
            if not (_is_valid_name(source) and _is_valid_name(target)):
                continue
            graph.relations.append(
                KnowledgeRelation(
                    source=source,
                    target=target,
                    type=normalize_relation(relation),
                    raw_label=relation or None,
                    provenance=provenance,
                )
            )

    @staticmethod
    def _dedupe(graph: KnowledgeGraph) -> None:
        """同名节点合并定义 / 别名；关系按 (源, 目标, 类型) 去重。"""
        nodes_by_name: dict[str, KnowledgeNode] = {}
        for node in graph.nodes:
            existing = nodes_by_name.get(node.name)
            if existing is None:
                nodes_by_name[node.name] = node
                continue
            if not existing.definition and node.definition:
                existing.definition = node.definition
            for alias in node.aliases:
                if alias not in existing.aliases:
                    existing.aliases.append(alias)
        graph.nodes = list(nodes_by_name.values())

        seen: set[tuple[str, str, RelationType]] = set()
        unique_relations: list[KnowledgeRelation] = []
        for relation in graph.relations:
            key = (relation.source, relation.target, relation.type)
            if key in seen:
                continue
            seen.add(key)
            unique_relations.append(relation)
        graph.relations = unique_relations


def build_extractor() -> KnowledgeExtractor:
    """按配置装配抽取服务（默认走 :func:`build_llm_client`）。"""
    return KnowledgeExtractor(build_llm_client())
