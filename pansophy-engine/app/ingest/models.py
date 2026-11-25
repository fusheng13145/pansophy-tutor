"""数据接入域：文档解析、清洗、分块的领域模型。"""
from pydantic import BaseModel, Field


class TextChunk(BaseModel):
    """单个可检索文本块，携带章节归属与原文区间用于溯源。"""

    index: int
    section: str | None = None
    content: str
    char_start: int
    char_end: int


class ParsedDocument(BaseModel):
    """解析分块后的文档产物，供知识点抽取与向量化链路消费。"""

    doc_name: str
    file_type: str
    chunks: list[TextChunk] = Field(default_factory=list)
