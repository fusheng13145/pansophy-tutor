"""文本清洗：去除冗余排版与不可见字符，保留语义与段落结构。"""
import re

# 零宽 / 不换行空格等不可见字符
_INVISIBLE = re.compile(r"[​‌‍﻿ ]")
# 控制字符（保留换行 \n 与制表 \t）
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MULTI_SPACE = re.compile(r"[ \t　]+")
_MULTI_NL = re.compile(r"\n{3,}")

_CJK_RE = re.compile(r"[一-鿿]")


def clean_text(text: str, *, merge_linebreaks: bool = True) -> str:
    """规范化空白、去除不可见与控制字符，并按需合并中文硬换行。

    ``merge_linebreaks=False`` 用于章节识别前的清洗：保留原始行结构，避免标题行与
    正文行被合并、导致小节标题丢失（section 归属与溯源依据随之为空）。
    """
    if not text:
        return ""
    text = _INVISIBLE.sub("", text)
    text = _CONTROL.sub("", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _MULTI_SPACE.sub(" ", text)
    text = _MULTI_NL.sub("\n\n", text)
    if merge_linebreaks:
        text = _merge_cjk_linebreaks(text)
    return text.strip()


def _merge_cjk_linebreaks(text: str) -> str:
    """换行两侧均为中文且前一字非句读标点时，视为同一段落的硬换行并合并。"""

    def repl(match: re.Match) -> str:
        before, after = match.group(1), match.group(2)
        if _is_cjk(before) and _is_cjk(after) and before not in "。！？；：…":
            return before + after
        return match.group(0)

    return re.sub(r"([^\n])\n([^\n])", repl, text)


def _is_cjk(ch: str) -> bool:
    return bool(ch) and bool(_CJK_RE.match(ch))
