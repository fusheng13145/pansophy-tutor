"""问答生成编排（T3.4 / QA-5、QA-6）：检索 → 图谱增强 → 上下文拼装 → 受控生成 → 溯源。

首版口径：
- 一次性请求返回完整答案 + 溯源条目；SSE 流式输出在联调阶段补充（LlmClient 协议已留扩展位）；
- 限定课程（`course_ref` / `course_id` 均非空）且文本块与图谱子图均无命中时，不调用模型，直接返回保守回答，避免脱离课程范围发挥；
- 通识问答（未限定课程）即使无检索命中仍调用模型，按通识提示口径回答一般知识，不得冒充课程资料结论；
- 对话模型不可达时抛 :class:`LlmUnavailableError`，由路由层转明确不可用语义，不伪装成功；
- 图谱存储降级时链路仍可纯文本作答，响应标注 ``DEGRADED``。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from app.common.contract import SourceCitation
from app.config import settings
from app.kg.llm import LlmClient, LlmUnavailableError, build_llm_client
from app.kg.repository import build_repository
from app.rag.context import assemble_messages, extract_citations
from app.rag.graph_context import GraphContext, GraphContextBuilder
from app.rag.hybrid import HybridRetriever
from app.rag.index_store import (
    IndexNotReadyError,
    get_embedder,
    get_keyword_index,
    get_vector_index,
    is_index_ready,
)
from app.rag.models import SearchHit
from app.rag.query_expansion import HydeExpander
from app.rag.rerank import LexicalReranker

FALLBACK_ANSWER = "课程资料中未找到相关依据。"


@dataclass
class QaResult:
    """一轮问答的生成结果与溯源。"""

    answer: str
    citations: list[SourceCitation]
    mode: str = "FULL"
    provider: str = ""
    model: str = ""
    used_llm: bool = True
    graph_degraded: bool = False
    hits: list[SearchHit] = field(default_factory=list)
    query_expansion: str = "off"
    answer_mode: str = "hybrid"
    temperature: float | None = None


class QaService:
    """面向检索器、图谱构建器与对话模型协议注入的问答领域服务。"""

    def __init__(
        self,
        retriever: HybridRetriever,
        graph_builder: GraphContextBuilder,
        llm: LlmClient,
        *,
        fallback_answer: str = FALLBACK_ANSWER,
        expander: HydeExpander | None = None,
        index_ready: Callable[[], bool] | None = None,
        reranker: LexicalReranker | None = None,
    ) -> None:
        self._retriever = retriever
        self._graph_builder = graph_builder
        self._llm = llm
        self._fallback_answer = fallback_answer
        self._expander = expander
        self._index_ready = index_ready
        self._reranker = reranker

    def answer(
        self,
        question: str,
        *,
        course_ref: str | None = None,
        course_id: int | None = None,
        chapter_id: int | None = None,
        history: list[dict] | None = None,
        mode: str = "hybrid",
        temperature: float | None = None,
    ) -> QaResult:
        general_knowledge = course_ref is None and course_id is None
        effective_temperature = settings.llm_temperature if temperature is None else temperature
        retrieval_enabled = mode in {"hybrid", "vector"}
        graph_enabled = mode in {"hybrid", "graph"}
        if not general_knowledge and retrieval_enabled and self._index_ready is not None \
                and not self._index_ready():
            raise IndexNotReadyError("课程检索索引尚未加载，请先完成文档入库或恢复索引快照")

        search_query = question
        expansion = "off"
        if retrieval_enabled and self._expander is not None:
            try:
                draft = self._expander.expand(question)
            except LlmUnavailableError:
                draft = None
            if draft:
                search_query = f"{question}\n{draft}"
                expansion = "hyde"
            else:
                expansion = "fallback"

        hits: list[SearchHit] = []
        if retrieval_enabled:
            candidate_k = settings.rerank_candidates if self._reranker is not None else None
            hits = self._retriever.retrieve(
                search_query, k=candidate_k, course_id=course_id, chapter_id=chapter_id
            )
            if self._reranker is not None:
                hits = self._reranker.rerank(
                    search_query, hits, top_k=settings.answer_context_top_k
                )
        graph = self._graph_builder.build(question, course_ref or "") \
            if graph_enabled else GraphContext()
        citations = extract_citations(hits, graph)

        # 限定课程且依据不足：文本与图谱均无命中，不调用模型，直接保守回答。
        # 通识问答与“仅大模型”模式不套用该限制，否则会被误拒答。
        if not hits and graph.is_empty and not general_knowledge and mode != "llm":
            return QaResult(
                answer=self._fallback_answer,
                citations=[],
                mode="DEGRADED" if graph.degraded else "FULL",
                provider=self._llm.provider,
                model=self._llm.model,
                used_llm=False,
                graph_degraded=graph.degraded,
                hits=hits,
                query_expansion=expansion,
                answer_mode=mode,
                temperature=effective_temperature,
            )

        messages = assemble_messages(
            question, hits, graph, history,
            general_knowledge=general_knowledge or mode == "llm",
        )
        answer_text = self._llm.chat(
            messages,
            temperature=effective_temperature,
            max_tokens=settings.llm_max_tokens,
        )

        return QaResult(
            answer=answer_text,
            citations=citations,
            mode="DEGRADED" if graph.degraded else "FULL",
            provider=self._llm.provider,
            model=self._llm.model,
            used_llm=True,
            graph_degraded=graph.degraded,
            hits=hits,
            query_expansion=expansion,
            answer_mode=mode,
            temperature=effective_temperature,
        )


def build_qa_service() -> QaService:
    """按默认装配检索器、图谱构建器与对话模型的问答服务。

    检索索引复用 :mod:`app.rag.index_store` 的跨请求单例，与 ingest 灌入落同一批索引。
    """
    embedder = get_embedder()
    retriever = HybridRetriever.from_settings(
        embedder, get_keyword_index(), get_vector_index(), settings
    )
    graph_builder = GraphContextBuilder(build_repository())
    llm = build_llm_client()
    expander = None
    if settings.hyde_enabled:
        expander = HydeExpander(
            llm,
            max_chars=settings.hyde_max_chars,
            temperature=settings.hyde_temperature,
            max_tokens=settings.hyde_max_tokens,
        )
    return QaService(
        retriever,
        graph_builder,
        llm,
        expander=expander,
        index_ready=is_index_ready,
        reranker=LexicalReranker(top_k=settings.answer_context_top_k)
        if settings.rerank_enabled else None,
    )
