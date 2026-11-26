"""T3.4 补强：模型输出后处理（思考标签 / 代码块围栏清理、空文本判定）。"""
import pytest

from app.kg.llm import sanitize_llm_text


def test_strips_think_tag():
    raw = "<think>\n推理过程：先确认协议栈…\n</think>\nTCP 是传输层协议。"
    assert sanitize_llm_text(raw) == "TCP 是传输层协议。"


def test_strips_code_fence_keeping_body():
    raw = "答案如下：\n```python\nprint('hi')\n```"
    assert sanitize_llm_text(raw) == "答案如下：\nprint('hi')"


def test_blank_input_returns_empty():
    assert sanitize_llm_text(None) == ""
    assert sanitize_llm_text("   \n ") == ""
    assert sanitize_llm_text("<think>推理</think>") == ""
