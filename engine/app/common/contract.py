"""引擎对外契约模型：与后端适配层一一对应。"""
from pydantic import BaseModel, Field


class SourceCitation(BaseModel):
    """溯源条目：回答结论对应的课程资料出处。"""

    doc: str
    section: str | None = None
    chunk: str | None = None
    evidence: str | None = None


class EngineResponse(BaseModel):
    """统一响应结构。mode 标注链路状态：FULL 完整 / DEGRADED 降级 / UNAVAILABLE 不可用。"""

    code: int = 0
    message: str = 'ok'
    mode: str = 'FULL'
    data: dict | None = None
    sources: list[SourceCitation] = Field(default_factory=list)
