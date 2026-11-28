"""图谱人工管理 HTTP 端点（T2.5 / CR-1 ~ CR-7）。

边界：本层只做请求解析、身份透传头读取与信封包装；业务规则与仓储编排在
:mod:`app.kg.review`。权限与课程归属校验由后端在调用前完成，引擎信任内部
透传的身份头（``X-Username``），仅留作修正痕迹的操作人。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.common.contract import EngineResponse
from app.kg.review import KgValidationError, ReviewService, build_review_service
from app.kg.subgraph import SubgraphService, build_subgraph_service
from app.kg.schema import (
    EntityType,
    KnowledgeNode,
    KnowledgeRelation,
    NodeStatus,
    RelationType,
)

router = APIRouter()

# ── 请求模型 ──────────────────────────────────────────────────────────────


class NodeCreateRequest(BaseModel):
    name: str
    definition: str | None = None
    type: EntityType = EntityType.CONCEPT
    aliases: list[str] = Field(default_factory=list)
    chapter: str | None = None
    chapter_ref: str | None = None


class NodeUpdateRequest(BaseModel):
    new_name: str | None = None
    definition: str | None = None
    aliases: list[str] | None = None
    chapter: str | None = None


class RelationRequest(BaseModel):
    source: str
    target: str
    type: RelationType | None = None
    raw_label: str | None = None
    confidence: float | None = None


class StatusRequest(BaseModel):
    status: NodeStatus


class MergeRequest(BaseModel):
    primary: str
    duplicates: list[str]


# ── 依赖装配（延迟建连，测试可覆盖）────────────────────────────────────────


def get_review_service() -> ReviewService:
    return build_review_service()


def get_subgraph_service() -> SubgraphService:
    return build_subgraph_service()


def _operator(request: Request) -> str | None:
    return request.headers.get("X-Username")


# ── 查询（CR-1 / CR-5）────────────────────────────────────────────────────


@router.get("/nodes")
def list_nodes(course_ref: str, status: str | None = None,
               service: ReviewService = Depends(get_review_service)) -> EngineResponse:
    node_status = NodeStatus(status) if status else None
    nodes = service.list_nodes(course_ref, status=node_status)
    return EngineResponse(data={"nodes": [n.model_dump(mode="json") for n in nodes]})


@router.get("/relations")
def list_relations(course_ref: str,
                   service: ReviewService = Depends(get_review_service)) -> EngineResponse:
    relations = service.list_relations(course_ref)
    return EngineResponse(data={"relations": [r.model_dump(mode="json") for r in relations]})


@router.get("/catalog")
def graph_catalog(course_ref: str, chapter: str | None = None, max_samples: int = 4,
                  service: SubgraphService = Depends(get_subgraph_service)) -> EngineResponse:
    return EngineResponse(data=service.catalog(
        course_ref, chapter=chapter, max_samples=max_samples,
    ))


@router.get("/subgraph")
def graph_subgraph(course_ref: str, mode: str = "overview",
                   chapter: str | None = None, page: int = 1,
                   page_size: int = 80, anchor: str | None = None,
                   service: SubgraphService = Depends(get_subgraph_service)) -> EngineResponse:
    return EngineResponse(data=service.subgraph(
        course_ref, mode=mode, chapter=chapter,
        page=page, page_size=page_size, anchor=anchor,
    ))


@router.get("/suggestions")
def list_suggestions(course_ref: str,
                     service: ReviewService = Depends(get_review_service)) -> EngineResponse:
    suggestions = service.suggest_merges(course_ref)
    return EngineResponse(data={"suggestions": [s.model_dump(mode="json") for s in suggestions]})


@router.get("/path")
def plan_learning_path(course_ref: str, target: str,
                       service: ReviewService = Depends(get_review_service)) -> EngineResponse:
    cleaned = (target or "").strip()
    if not cleaned:
        raise KgValidationError("目标知识点不能为空")
    plan = service.plan_learning_path(course_ref, cleaned)
    return EngineResponse(data=plan.model_dump(mode="json"))


# ── 知识点写操作（CR-2 / CR-3 / CR-4）──────────────────────────────────────


@router.post("/nodes")
def create_node(course_ref: str, request: Request, body: NodeCreateRequest,
                service: ReviewService = Depends(get_review_service)) -> EngineResponse:
    node = KnowledgeNode(
        type=body.type,
        name=body.name,
        definition=body.definition,
        aliases=body.aliases,
        chapter=body.chapter,
        chapter_ref=body.chapter_ref,
        status=NodeStatus.CANDIDATE,
        course_ref=course_ref,
    )
    service.add_node(node)
    return EngineResponse(data={"node": node.model_dump(mode="json")})


@router.put("/nodes/{name}")
def update_node(name: str, course_ref: str, request: Request, body: NodeUpdateRequest,
                service: ReviewService = Depends(get_review_service)) -> EngineResponse:
    operator = _operator(request)
    target = name
    if body.new_name and body.new_name.strip() and body.new_name != name:
        service.rename(course_ref, name, body.new_name.strip(), by=operator)
        target = body.new_name.strip()
    service.update(
        course_ref, target,
        definition=body.definition, aliases=body.aliases,
        chapter=body.chapter, by=operator,
    )
    return EngineResponse(data={"name": target})


@router.delete("/nodes/{name}")
def delete_node(name: str, course_ref: str,
                service: ReviewService = Depends(get_review_service)) -> EngineResponse:
    removed = service.reject(course_ref, name)
    return EngineResponse(data={"removed": removed})


@router.post("/nodes/{name}/status")
def change_status(name: str, course_ref: str, request: Request, body: StatusRequest,
                  service: ReviewService = Depends(get_review_service)) -> EngineResponse:
    changed = service.set_status(course_ref, name, body.status, by=_operator(request))
    return EngineResponse(data={"changed": changed, "status": body.status.value})


# ── 关系写操作（CR-6 / CR-7）──────────────────────────────────────────────


@router.post("/relations")
def create_relation(course_ref: str, body: RelationRequest,
                    service: ReviewService = Depends(get_review_service)) -> EngineResponse:
    relation = KnowledgeRelation(
        source=body.source,
        target=body.target,
        type=body.type or RelationType.RELATED,
        raw_label=body.raw_label,
        confidence=body.confidence,
    )
    service.add_relation(course_ref, relation)
    return EngineResponse(data={"relation": relation.model_dump(mode="json")})


@router.put("/relations")
def update_relation(course_ref: str, request: Request, body: RelationRequest,
                     service: ReviewService = Depends(get_review_service)) -> EngineResponse:
    updated = service.update_relation(
        course_ref, body.source, body.target,
        rel_type=body.type, raw_label=body.raw_label, by=_operator(request),
    )
    return EngineResponse(data={"updated": updated})


@router.delete("/relations")
def delete_relation(course_ref: str, source: str, target: str,
                    service: ReviewService = Depends(get_review_service)) -> EngineResponse:
    removed = service.delete_relation(course_ref, source, target)
    return EngineResponse(data={"removed": removed})


# ── 实体对齐合并（CR-3）───────────────────────────────────────────────────


@router.post("/merge")
def merge_nodes(course_ref: str, request: Request, body: MergeRequest,
                service: ReviewService = Depends(get_review_service)) -> EngineResponse:
    summary = service.merge(course_ref, body.primary, body.duplicates, by=_operator(request))
    return EngineResponse(data={"summary": summary.model_dump(mode="json")})
