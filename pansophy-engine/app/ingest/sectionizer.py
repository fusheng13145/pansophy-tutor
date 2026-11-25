"""章节识别：按常见教材标题行切分章节段，作为文本块的 section 归属。"""
import re

_HEADING = re.compile(
    r"^\s*("
    r"第\s*[零一二三四五六七八九十百千万0-9]+\s*[章篇节]"
    r"|Chapter\s*\d+"
    r"|\d+(?:\.\d+)+\s+\S[^\n]{0,60}"
    r")",
    re.IGNORECASE,
)


def split_sections(text: str) -> list[tuple[str | None, str]]:
    """返回 [(标题, 章节正文), ...]；无标题文档返回 [(None, 全文)]。"""
    sections: list[tuple[str | None, str]] = []
    current_title: str | None = None
    buffer: list[str] = []

    for line in text.split("\n"):
        stripped = line.strip()
        if _HEADING.match(line) and stripped and len(stripped) <= 60:
            if buffer:
                sections.append((current_title, "\n".join(buffer).strip()))
                buffer = []
            current_title = stripped
        else:
            buffer.append(line)

    if buffer:
        sections.append((current_title, "\n".join(buffer).strip()))

    return [(title, body) for title, body in sections if body]
