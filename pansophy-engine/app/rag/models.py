"""检索域（RAG）领域模型：向量化记录与命中结果。"""
from pydantic import BaseModel, Field


class EmbeddingRecord(BaseModel):
    """一条可检索记录：原文文本、归属与对应向量。"""

    id: str
    text: str
    course_id: int | None = None
    chapter_id: int | None = None
    vector: list[float]
    meta: dict[str, str] = Field(default_factory=dict)


class SearchHit(BaseModel):
    """向量检索命中：记录本体与相似度得分（余弦，0~1 区间附近）。"""

    record: EmbeddingRecord
    score: float
