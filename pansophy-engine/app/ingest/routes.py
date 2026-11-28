"""文档入库 HTTP 端点（M7 前置）。

边界：本层只做 multipart 解析、归属字段透传与信封包装；解析、灌入、抽取编排在
:mod:`app.ingest.service`。课程归属与权限校验由后端在调用前完成，引擎信任内部透传身份头。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.common.contract import EngineResponse
from app.ingest.parser import UnsupportedDocumentError
from app.ingest.service import IngestionService, build_ingestion_service

router = APIRouter()


def get_ingestion_service() -> IngestionService:
    return build_ingestion_service()


def _suffix(file_name: str) -> str:
    dot = file_name.rfind(".")
    return file_name[dot + 1:].lower() if dot >= 0 else ""


@router.delete("/documents")
async def delete_document(
    doc_name: str,
    course_ref: str | None = None,
    service: IngestionService = Depends(get_ingestion_service),
) -> EngineResponse:
    """删除文档的文本索引记录与图谱候选节点，供后端文档删除级联调用。"""
    result = service.delete_document(doc_name, course_ref=course_ref)
    return EngineResponse(code=0, message="ok", data=result)


@router.post("")
async def ingest(
    file: UploadFile = File(...),
    course_ref: str | None = Form(None),
    course_id: int | None = Form(None),
    chapter_id: int | None = Form(None),
    chapter_ref: str | None = Form(None),
    file_type: str | None = Form(None),
    index_only: bool = Form(False),
    graph_only: bool = Form(False),
    doc_name: str | None = Form(None),
    service: IngestionService = Depends(get_ingestion_service),
) -> EngineResponse:
    raw = await file.read()
    if not raw:
        return EngineResponse(code=400, message="上传文件为空", mode="DEGRADED")
    if index_only and graph_only:
        return EngineResponse(code=400, message="index_only 与 graph_only 不能同时为真", mode="DEGRADED")

    effective_name = (doc_name or "").strip() or file.filename or "未命名"
    # 后缀优先取后端白名单校验后透传的 file_type；filename 在非 ASCII 场景可能被
    # multipart 编码（RFC 2047）导致后缀解析失败，仅作兜底。
    suffix = (file_type or _suffix(effective_name)).strip().lower()
    try:
        result = service.ingest(
            effective_name,
            suffix,
            raw,
            course_ref=course_ref,
            course_id=course_id,
            chapter_id=chapter_id,
            chapter_ref=chapter_ref,
            graph_enabled=not index_only,
            graph_only=graph_only,
        )
    except UnsupportedDocumentError as exc:
        return EngineResponse(code=400, message=str(exc), mode="DEGRADED")

    return EngineResponse(
        code=0,
        message="ok",
        mode=result.mode,
        data={
            "chunk_count": result.chunk_count,
            "indexed": result.indexed,
            "nodes_upserted": result.nodes_upserted,
            "relations_upserted": result.relations_upserted,
            "graph_degraded": result.graph_degraded,
            "chunks": result.chunks,
        },
    )
