"""上下文拼装与受控提示词（T3.3 / QA-4）：文本召回块 + 图谱子图 + 历史 → 消息序列。

本层只做编排与模板约束，不调用模型；模型生成在 T3.4 的问答编排服务中完成。
溯源条目由召回记录元数据与图谱节点映射，供响应信封 ``sources`` 回填（QA-6）。
"""
from __future__ import annotations

from app.common.contract import SourceCitation
from app.rag.graph_context import GraphContext
from app.rag.models import SearchHit
from app.kg.schema import KnowledgeNode, KnowledgeRelation

SYSTEM_PROMPT = """你是课程《计算机网络》的教学助教。请严格依据下方提供的课程资料片段与相关知识点图谱作答：
1. 答案必须基于给定上下文；上下文未覆盖的内容，明确说明“课程资料中未找到相关依据”，不得编造课程外结论；
2. 区分课程资料支持的结论与一般常识，依据不足时保守表述，不夸大确定性；
3. 使用中文作答，条理清晰；引用知识点时给出其名称；
4. 问题包含多个子问或要求列举时逐项回答，优先使用资料中的关键术语、协议名与机制名，不要只给概括。"""

GENERAL_SYSTEM_PROMPT = """你是「泛知助教」，一个面向课程学习的 AI 助手。当前未限定具体课程：
1. 通用概念可以回答，但必须注明属于一般常识，不得冒充课程资料结论；
2. 涉及具体课程内容而上下文未覆盖时，明确说明“课程资料中未找到相关依据”，不得编造具体课程结论；
3. 用户说“本课程 / 这门课”但当前未指定课程时，先说明当前是通识模式，再给出该学科的一般性知识框架作为参考，不要只回复“未找到依据”；
4. 用户询问你的身份或能力时，直接介绍你是泛知助教，并说明可以回答课程学习与一般知识问题；
5. 使用中文作答，条理清晰。"""

# 图谱邻居 / 关系纳入上下文的上限，避免子图膨胀挤占生成窗口。
MAX_GRAPH_NODES = 10
MAX_GRAPH_RELATIONS = 10
# 单个知识点定义注入提示词的字符上限。
MAX_DESCRIPTION_LEN = 200


def _trim_description(text: str | None) -> str:
    if not text:
        return ""
    compact = " ".join(text.split())
    return compact if len(compact) <= MAX_DESCRIPTION_LEN else compact[:MAX_DESCRIPTION_LEN] + "…"


def _hit_block(hit: SearchHit, index: int) -> str:
    meta = hit.record.meta or {}
    section = meta.get("section")
    location = f"（{section}）" if section else ""
    return f"[{index}] {hit.record.text}{location}"


def _node_line(node: KnowledgeNode) -> str:
    definition = f"：{_trim_description(node.definition)}" if node.definition else ""
    chapter = f"〔{node.chapter}〕" if node.chapter else ""
    return f"- {node.name}{chapter}{definition}"


def _relation_line(rel: KnowledgeRelation) -> str:
    label = rel.raw_label or rel.type.value
    return f"- {rel.source} —{label}→ {rel.target}"


def graph_block(graph: GraphContext) -> str:
    """把图谱子图渲染为可读的结构化上下文片段；无图谱内容时返回空串。"""
    if graph.is_empty:
        return ""

    parts: list[str] = []
    if graph.matched:
        parts.append("命中知识点：")
        parts.extend(_node_line(node) for node in graph.matched[:MAX_GRAPH_NODES])
    if graph.neighbors:
        parts.append("相关相邻知识点：")
        parts.extend(_node_line(node) for node in graph.neighbors[:MAX_GRAPH_NODES])
    if graph.relations:
        parts.append("知识点关系：")
        parts.extend(_relation_line(rel) for rel in graph.relations[:MAX_GRAPH_RELATIONS])
    return "\n".join(parts)


def assemble_messages(
    question: str,
    hits: list[SearchHit],
    graph: GraphContext,
    history: list[dict] | None = None,
    *,
    general_knowledge: bool = False,
) -> list[dict]:
    """拼装模型消息序列：系统约束 + 多轮历史 + 本轮上下文与问题。

    ``general_knowledge`` 为 True 表示未限定课程的通识问答，采用区分一般常识的提示口径。
    """
    text_blocks = "\n".join(_hit_block(hit, i) for i, hit in enumerate(hits, start=1))
    graph_text = graph_block(graph)

    user_parts = ["【课程资料片段】"]
    user_parts.append(text_blocks.strip() or "（无召回文本片段）")
    if graph_text:
        user_parts.append("\n【相关知识点图谱】")
        user_parts.append(graph_text)
    user_parts.append(f"\n问题：{question}")

    system_prompt = GENERAL_SYSTEM_PROMPT if general_knowledge else SYSTEM_PROMPT
    messages: list[dict] = [{"role": "system", "content": system_prompt}]
    for entry in history or []:
        role = entry.get("role")
        content = entry.get("content")
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": "\n".join(user_parts)})
    return messages


def extract_citations(hits: list[SearchHit], graph: GraphContext) -> list[SourceCitation]:
    """从召回块元数据与图谱节点映射去重溯源条目。"""
    citations: list[SourceCitation] = []
    seen: set[tuple[str, str | None, str | None, str | None]] = set()

    for hit in hits:
        meta = hit.record.meta or {}
        citation = SourceCitation(
            doc=meta.get("doc") or hit.record.id,
            section=meta.get("section"),
            chunk=meta.get("chunk"),
            evidence=meta.get("evidence") or hit.record.text[:120],
        )
        key = (citation.doc, citation.section, citation.chunk, citation.evidence)
        if key not in seen:
            seen.add(key)
            citations.append(citation)

    for node in graph.matched:
        citation = SourceCitation(
            doc="知识点",
            section=node.name,
            chunk=None,
            evidence=node.definition,
        )
        key = (citation.doc, citation.section, citation.chunk, citation.evidence)
        if key not in seen:
            seen.add(key)
            citations.append(citation)

    return citations
