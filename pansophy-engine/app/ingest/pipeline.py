"""解析 → 清洗 → 章节标注 → 分块编排。"""
from app.config import settings

from .cleaner import clean_text
from .models import ParsedDocument, TextChunk
from .parser import parse_bytes
from .sectionizer import split_sections
from .splitter import split_text


def parse_and_chunk(doc_name: str, file_type: str, raw: bytes) -> ParsedDocument:
    """把上传文档解析为带章节归属与字符区间的文本块集合。"""
    raw_text = parse_bytes(doc_name, file_type, raw)
    # 先保留行结构做章节识别，再在章节正文内合并中文硬换行；顺序颠倒会把标题行
    # 与正文行粘成一段，导致 section 归属与溯源章节丢失。
    text = clean_text(raw_text, merge_linebreaks=False)

    chunks: list[TextChunk] = []
    index = 0
    for section_title, section_text in split_sections(text):
        section_chunks = split_text(
            clean_text(section_text),
            chunk_size=settings.chunk_size,
            overlap=settings.chunk_overlap,
            section=section_title,
            start_index=index,
        )
        chunks.extend(section_chunks)
        index += len(section_chunks)

    return ParsedDocument(
        doc_name=doc_name,
        file_type=file_type.lower().lstrip("."),
        chunks=chunks,
    )
