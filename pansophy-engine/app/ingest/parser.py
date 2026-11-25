"""按文件格式解析为纯文本：PDF / DOCX / TXT。"""
import io

import docx2txt
import pypdf

SUPPORTED_TYPES = {"pdf", "docx", "txt"}


class UnsupportedDocumentError(ValueError):
    """不支持的文档格式。"""


def parse_bytes(file_name: str, file_type: str, raw: bytes) -> str:
    """解析上传字节为纯文本；不支持的格式抛出 UnsupportedDocumentError。"""
    file_type = file_type.lower().lstrip(".")
    if file_type not in SUPPORTED_TYPES:
        raise UnsupportedDocumentError(f"不支持的文件格式：{file_type}（{file_name}）")

    if file_type == "pdf":
        return _parse_pdf(raw)
    if file_type == "docx":
        return _parse_docx(raw)
    return raw.decode("utf-8", errors="replace")


def _parse_pdf(raw: bytes) -> str:
    reader = pypdf.PdfReader(io.BytesIO(raw))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def _parse_docx(raw: bytes) -> str:
    return docx2txt.process(io.BytesIO(raw)) or ""
