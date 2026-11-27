"""T3.4 补强：模型输出后处理（思考标签 / 代码块围栏清理、空文本判定）与云端调用端点。"""
import httpx
import pytest

from app.kg import llm as llm_module
from app.kg.llm import LlmUnavailableError, OpenAiCompatibleLlmClient, build_llm_client, sanitize_llm_text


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


def test_chat_uses_normalized_endpoint_and_bearer_token(monkeypatch):
    calls: list[dict] = []

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append({"url": url, "headers": headers, "json": json})
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "TCP 是传输层协议。"}}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(llm_module.httpx, "post", fake_post)
    client = OpenAiCompatibleLlmClient("https://api.deepseek.com", "deepseek-flash", api_key="sk-test")

    content = client.chat([{"role": "user", "content": "TCP 在哪一层？"}], max_tokens=128)

    assert content == "TCP 是传输层协议。"
    assert calls[0]["url"] == "https://api.deepseek.com/v1/chat/completions"
    assert calls[0]["headers"]["Authorization"] == "Bearer sk-test"
    assert calls[0]["json"]["model"] == "deepseek-flash"
    assert calls[0]["json"]["max_tokens"] == 128


def test_upstream_402_reports_balance(monkeypatch):
    def fake_post(url, json=None, headers=None, timeout=None):
        return httpx.Response(
            402,
            json={"error": "insufficient balance"},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(llm_module.httpx, "post", fake_post)
    client = OpenAiCompatibleLlmClient("https://api.deepseek.com", "deepseek-flash", api_key="sk-test")

    with pytest.raises(LlmUnavailableError) as exc:
        client.chat([{"role": "user", "content": "hi"}])
    assert "402" in str(exc.value)
    assert "余额不足" in str(exc.value)


def test_missing_key_is_reported_by_name(monkeypatch):
    """密钥为空且关闭 Ollama 降级时，构建应直接报出缺失变量名（不依赖本机 .env）。"""
    monkeypatch.setattr(llm_module.settings, "llm_api_key", "")
    monkeypatch.setattr(llm_module.settings, "model_fallback_enabled", False)
    with pytest.raises(LlmUnavailableError) as exc:
        build_llm_client()
    assert "LLM_API_KEY" in str(exc.value)
