"""递归字符分块：优先按段落 / 句子切分，超限再按字符回退，相邻块保留重叠。"""
from .models import TextChunk

_SEPARATORS = ["\n\n", "\n", "。", "；", "！", "？", ". ", " ", ""]


def _split_unit(text: str, separators: list[str], chunk_size: int) -> list[str]:
    """递归拆分出长度不超过 chunk_size 的文本单元，保留分隔符。"""
    if len(text) <= chunk_size:
        return [text]

    for i, sep in enumerate(separators):
        if sep == "":
            break
        if sep in text:
            parts = text.split(sep)
            units: list[str] = []
            for part in parts:
                if len(part) > chunk_size:
                    units.extend(_split_unit(part, separators[i + 1 :], chunk_size))
                else:
                    units.append(part)
            return [u + sep if idx < len(units) - 1 else u for idx, u in enumerate(units)]

    # 无可用分隔符：按字符硬切
    return [text[j : j + chunk_size] for j in range(0, len(text), chunk_size)]


def split_text(
    text: str,
    chunk_size: int = 500,
    overlap: int = 100,
    section: str | None = None,
    start_index: int = 0,
) -> list[TextChunk]:
    """将一段文本切分为带序号、章节归属与字符区间的文本块。"""
    if not text.strip():
        return []

    units = _split_unit(text, _SEPARATORS, chunk_size)

    packed: list[str] = []
    current = ""
    for unit in units:
        if not current:
            current = unit
        elif len(current) + len(unit) <= chunk_size:
            current += unit
        else:
            packed.append(current)
            tail = current[-overlap:] if overlap > 0 else ""
            current = tail + unit
    if current:
        packed.append(current)

    chunks: list[TextChunk] = []
    cursor = 0
    for i, content in enumerate(packed):
        start = cursor
        end = start + len(content)
        chunks.append(
            TextChunk(
                index=start_index + i,
                section=section,
                content=content,
                char_start=start,
                char_end=end,
            )
        )
        cursor = end - overlap if i < len(packed) - 1 else end
    return chunks
