"""数据接入域：文档解析、清洗与分块。"""
from .models import ParsedDocument, TextChunk
from .parser import UnsupportedDocumentError
from .pipeline import parse_and_chunk

__all__ = ["ParsedDocument", "TextChunk", "UnsupportedDocumentError", "parse_and_chunk"]
