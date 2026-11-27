"""T6.1 HyDE 扩展器测试：提示词、长度上限、空输出与故障语义（不触达真实模型）。"""
import pytest

from app.kg.llm import LlmUnavailableError
from app.rag.query_expansion import HydeExpander


class _FakeLlm:
    provider = "fake"
    model = "fake-model"

    def __init__(self, text: str = "假设性说明", *, fail: bool = False) -> None:
        self._text = text
        self._fail = fail
        self.calls: list[dict] = []

    def chat(self, messages, *, temperature=None, max_tokens=None) -> str:
        self.calls.append(
            {"messages": messages, "temperature": temperature, "max_tokens": max_tokens}
        )
        if self._fail:
            raise LlmUnavailableError("model down")
        return self._text


def test_expand_sends_question_and_caps_text():
    llm = _FakeLlm("假设  TCP   通过序号确认保证可靠传输  ")

    draft = HydeExpander(llm, max_chars=6, temperature=0.3, max_tokens=300).expand("TCP 如何可靠传输？")

    assert draft == "假设 TCP"
    call = llm.calls[0]
    assert call["messages"][-1] == {"role": "user", "content": "TCP 如何可靠传输？"}
    assert "假设性" in call["messages"][0]["content"]
    assert call["temperature"] == 0.3
    assert call["max_tokens"] == 300


def test_expand_returns_none_on_blank_output():
    assert HydeExpander(_FakeLlm("   ")).expand("问题") is None


def test_expand_propagates_unavailable():
    with pytest.raises(LlmUnavailableError):
        HydeExpander(_FakeLlm(fail=True)).expand("问题")
