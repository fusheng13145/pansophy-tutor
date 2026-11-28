"""问答 HTTP 端点（T3.4 / QA-5、QA-6）。

边界：本层只做请求解析、信封包装与不可用语义转换；检索、图谱增强、生成编排在
:mod:`app.rag.qa`。课程归属与权限校验由后端在调用前完成，引擎信任内部透传身份头。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.common.contract import EngineResponse
from app.kg.llm import LlmUnavailableError
from app.rag.index_store import IndexNotReadyError
from app.rag.qa import QaService, build_qa_service

router = APIRouter()


class QaAskRequest(BaseModel):
    question: str
    course_ref: str | None = None
    course_id: int | None = None
    chapter_id: int | None = None
    history: list[dict] = Field(default_factory=list)
    mode: str = "hybrid"
    temperature: float | None = Field(default=None, ge=0.0, le=1.0)


def get_qa_service() -> QaService:
    return build_qa_service()


def _hit_payload(hits) -> list[dict]:
    return [
        {
            "id": hit.record.id,
            "text": hit.record.text,
            "meta": hit.record.meta,
            "score": hit.score,
        }
        for hit in hits
    ]


@router.post("/ask")
def ask(body: QaAskRequest, service: QaService = Depends(get_qa_service)) -> EngineResponse:
    question = body.question.strip()
    if not question:
        return EngineResponse(code=400, message="问题不能为空", mode="DEGRADED")
    if body.mode not in {"hybrid", "graph", "vector", "llm"}:
        return EngineResponse(code=400, message="不支持的问答模式", mode="DEGRADED")

    try:
        result = service.answer(
            question,
            course_ref=body.course_ref,
            course_id=body.course_id,
            chapter_id=body.chapter_id,
            history=body.history,
            mode=body.mode,
            temperature=body.temperature,
        )
    except LlmUnavailableError as exc:
        # 带上游原因（余额不足 / 鉴权失败 / 限流 / 连接失败），便于定位；不含密钥与响应体
        reason = str(exc).strip()
        return EngineResponse(
            code=503,
            message=f"对话模型不可用：{reason}" if reason else "对话模型不可用，已降级",
            mode="UNAVAILABLE",
        )
    except IndexNotReadyError as exc:
        # 索引为空与“资料中没有依据”是两件事：前者是服务未就绪，必须显式 503。
        return EngineResponse(code=503, message=str(exc), mode="UNAVAILABLE")

    return EngineResponse(
        code=0,
        message="ok",
        mode=result.mode,
        data={
            "answer": result.answer,
            "answer_mode": result.answer_mode,
            "temperature": result.temperature,
            "provider": result.provider,
            "model": result.model,
            "used_llm": result.used_llm,
            "graph_degraded": result.graph_degraded,
            "query_expansion": result.query_expansion,
            "hits": _hit_payload(result.hits),
        },
        sources=[c.model_dump(mode="json") for c in result.citations],
    )
