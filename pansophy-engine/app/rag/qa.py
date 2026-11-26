"""问答生成编排（T3.4 / QA-5、QA-6）：检索 → 图谱增强 → 上下文拼装 → 受控生成 → 溯源。

首版口径：
- 一次性请求返回完整答案 + 溯源条目；SSE 流式输出在联调阶段补充（LlmClient 协议已留扩展位）；
- 文本块与图谱子图均无命中时，不调用模型，直接返回保守回答，避免脱离课程范围发挥；
- 对话模型不可达时抛 :class:`LlmUnavailableError`，由路由层转明确不可用语义，不伪装成功；
- 图谱存储降级时链路仍可纯文本作答，响应标注 ``DEGRADED``。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.common.contract import SourceCitation
from app.config import settings
from app.kg.llm import LlmClient, build_llm_client
from app.kg.repository import build_repository
from app.rag.context import assemble_messages, extract_citations
from app.rag.factory import build_embedder
from app.rag.graph_context import GraphContext, GraphContextBuilder
from app.rag.hybrid import HybridRetriever
from app.rag.keyword_index import Bm25KeywordIndex
from app.rag.models import SearchHit
from app.rag.vector_index import InMemoryVectorIndex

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


class QaService:
    """面向检索器、图谱构建器与对话模型协议注入的问答领域服务。"""

    def __init__(
        self,
        retriever: HybridRetriever,
        graph_builder: GraphContextBuilder,
        llm: LlmClient,
        *,
        fallback_answer: str = FALLBACK_ANSWER,
    ) -> None:
        self._retriever = retriever
        self._graph_builder = graph_builder
        self._llm = llm
        self._fallback_answer = fallback_answer

    def answer(
        self,
        question: str,
        *,
        course_ref: str | None = None,
        course_id: int | None = None,
        chapter_id: int | None = None,
        history: list[dict] | None = None,
    ) -> QaResult:
        hits = self._retriever.retrieve(
            question, course_id=course_id, chapter_id=chapter_id
        )
        graph = self._graph_builder.build(question, course_ref or "")
        citations = extract_citations(hits, graph)

        # 依据不足：文本与图谱均无命中，不调用模型，直接保守回答。
        if not hits and graph.is_empty:
            return QaResult(
                answer=self._fallback_answer,
                citations=[],
                mode="DEGRADED" if graph.degraded else "FULL",
                provider=self._llm.provider,
                model=self._llm.model,
                used_llm=False,
                graph_degraded=graph.degraded,
                hits=hits,
            )

        messages = assemble_messages(
            question, hits, graph, history,
            general_knowledge=not course_ref,
        )
        answer_text = self._llm.chat(
            messages,
            temperature=settings.llm_temperature,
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
        )


def build_qa_service() -> QaService:
    """按默认装配检索器、图谱构建器与对话模型的问答服务。"""
    embedder = build_embedder()
    keyword_index = Bm25KeywordIndex()
    vector_index = InMemoryVectorIndex()
    retriever = HybridRetriever.from_settings(
        embedder, keyword_index, vector_index, settings
    )
    graph_builder = GraphContextBuilder(build_repository())
    llm = build_llm_client()
    return QaService(retriever, graph_builder, llm)
