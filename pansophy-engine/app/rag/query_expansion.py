"""HyDE 查询扩展（T6.1 / QA-8）。

由对话模型先写一段假设性教材说明，再用“原问题 + 假设文本”去召回，缓解提问过短、
术语不足导致的语义错配。假设文本只参与检索，不进入引用或答案；模型不可用 / 返回空
时由问答编排回退原问题，基础链路不受影响。
"""
from __future__ import annotations

from app.kg.llm import LlmClient, sanitize_llm_text

HYDE_PROMPT = (
    "你是计算机网络课程助教。针对用户问题写一段 120 字以内的教材式假设性说明，"
    "用于检索相似课程资料；只输出说明正文，不分点，不编造具体页码、数字或引用。"
)


class HydeExpander:
    """假设性答案生成器；只负责生成检索文本，不做召回与判分。"""

    def __init__(
        self,
        llm: LlmClient,
        *,
        max_chars: int = 200,
        temperature: float = 0.3,
        max_tokens: int = 300,
    ) -> None:
        self._llm = llm
        self._max_chars = max_chars
        self._temperature = temperature
        self._max_tokens = max_tokens

    def expand(self, question: str) -> str | None:
        """返回压缩后的假设文本；空输出返回 None，模型故障向上抛由编排层回退。"""
        text = self._llm.chat(
            [
                {"role": "system", "content": HYDE_PROMPT},
                {"role": "user", "content": question},
            ],
            temperature=self._temperature,
            max_tokens=self._max_tokens,
        )
        cleaned = " ".join(sanitize_llm_text(text).split())
        if not cleaned:
            return None
        return cleaned[: self._max_chars]
