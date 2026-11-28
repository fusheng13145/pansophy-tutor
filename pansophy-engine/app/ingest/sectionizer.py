"""章节识别：按常见教材标题行切分章节段，作为文本块的 section 归属。

教材 PDF/DOCX 转文本时，页眉、页码、单位行、IP 示例行常与标题同形，不能一律当章节。
本层按“章标题必须带标题文字、编号标题最多三级且以 1~9 开头、标题须含中文、排除 IP /
纯单位行”的规则收紧识别；同名页眉段若正文极短则丢弃，避免把知识点挂到错误章节。
"""
import re

_CHAPTER = re.compile(
    r"^第\s*[零一二三四五六七八九十百千万0-9]+\s*章\s+\S",
    re.IGNORECASE,
)
_APPENDIX = re.compile(
    r"^附\s*录\s*[A-Za-z一二三四五六七八九十0-9]+\s*\S",
    re.IGNORECASE,
)
_NUMBERED = re.compile(
    r"^([1-9]\d?)\.\d+(?:\.\d+)?(?!\.)\s+(\S.*)$"
)
_CJK = re.compile(r"[\u4e00-\u9fff]")
_IP_LIKE = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){2,}\b")
_TRAILING_PAGE = re.compile(r"\s+\d{1,4}\s*$")
_UNIT_ONLY = re.compile(r"^(?:GHz|MHz|Gbit/s|Mbit/s|kbit/s|bit/s|A|V|W)$", re.IGNORECASE)
_UNIT_PREFIX = re.compile(r"^(?:GHz|MHz|Gbit/s|Mbit/s|kbit/s|bit/s)(?:$|[（(])", re.IGNORECASE)


def _strip_page_number(line: str) -> str:
    """去掉页眉标题尾部的页码，例如 ``1.7.5 TCP/IP 的体系结构 36``。"""
    return _TRAILING_PAGE.sub("", line).strip()


def _is_heading(line: str) -> bool:
    stripped = line.strip()
    if not stripped or len(stripped) > 80:
        return False
    if _CHAPTER.match(stripped):
        return True
    if _APPENDIX.match(stripped):
        return True
    numbered = _NUMBERED.match(stripped)
    if not numbered:
        return False
    title = numbered.group(2).strip()
    if not _CJK.search(title):
        return False
    if _UNIT_PREFIX.match(title) or _UNIT_ONLY.match(title):
        return False
    if _IP_LIKE.search(title):
        return False
    return True


def _dedupe_page_headers(sections: list[tuple[str | None, str]]) -> list[tuple[str | None, str]]:
    """同名标题只保留正文最长的一段；页眉重复的短段丢弃，避免知识挂错章节。"""
    kept: list[tuple[str | None, str]] = []
    by_key: dict[str, int] = {}
    for title, body in sections:
        key = re.sub(r"\s+", "", title or "")
        if key and key in by_key:
            index = by_key[key]
            old_title, old_body = kept[index]
            if len(body) >= len(old_body):
                kept[index] = (old_title, body)
            continue
        by_key[key] = len(kept)
        kept.append((title, body))
    return kept


def split_sections(text: str) -> list[tuple[str | None, str]]:
    """返回 [(标题, 章节正文), ...]；无标题文档返回 [(None, 全文)]。"""
    sections: list[tuple[str | None, str]] = []
    current_title: str | None = None
    buffer: list[str] = []

    for line in text.split("\n"):
        stripped = line.strip()
        candidate = _strip_page_number(stripped)
        if _is_heading(candidate):
            if buffer:
                sections.append((current_title, "\n".join(buffer).strip()))
                buffer = []
            current_title = candidate
        else:
            buffer.append(line)

    if buffer:
        sections.append((current_title, "\n".join(buffer).strip()))

    filtered = [(title, body) for title, body in sections if body]
    return _dedupe_page_headers(filtered)
