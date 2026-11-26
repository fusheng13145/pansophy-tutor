"""对话大模型客户端（T2.2）：OpenAI 兼容消息接口，云端 API 与本地 Ollama 同口径。

生产主线为云端 OpenAI 兼容 API；本地 Ollama 仅为开发阶段省成本的等价实现，
切换后端只改装配，链路面向 :class:`LlmClient` 协议，不绑定本地后端。

与嵌入提供方一致：服务不可达、超时或响应不可解析时抛
:class:`LlmUnavailableError`，由上层按降级语义处理，不伪装成功。
"""
from __future__ import annotations

import re
from typing import Protocol, runtime_checkable

import httpx

from app.config import settings


class LlmUnavailableError(RuntimeError):
    """对话模型不可达、超时或响应不可用；上层据此降级，不把失败包装成成功。"""


_THINK_TAG = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_CODE_FENCE = re.compile(r"```[a-zA-Z]*\n?(.*?)```", re.DOTALL)


def sanitize_llm_text(text: str | None) -> str:
    """清理模型原始输出：剥离思考链标签与代码块围栏，保留正文；空白返回空串。"""
    if not text:
        return ""
    text = _THINK_TAG.sub("", text)
    text = _CODE_FENCE.sub(r"\1", text)
    return text.strip()


@runtime_checkable
class LlmClient(Protocol):
    """对话模型统一接口：消息序列 -> 模型文本。"""

    provider: str
    model: str

    def chat(
        self,
        messages: list[dict],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        """发送消息序列，返回模型生成文本。"""


class OpenAiCompatibleLlmClient:
    """OpenAI 兼容 ``/v1/chat/completions`` 客户端（Ollama / DeepSeek 通用）。"""

    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        api_key: str = "",
        timeout: float = 60.0,
        provider: str = "openai",
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._api_key = api_key
        self._timeout = timeout
        self.provider = provider
        self.model = model

    def chat(
        self,
        messages: list[dict],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        payload: dict = {"model": self._model, "messages": messages, "stream": False}
        if temperature is not None:
            payload["temperature"] = temperature
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        try:
            response = httpx.post(
                f"{self._base_url}/v1/chat/completions",
                json=payload,
                headers=headers,
                timeout=self._timeout,
            )
            response.raise_for_status()
            data = response.json()
            content = sanitize_llm_text(data["choices"][0]["message"]["content"])
            if not content:
                raise LlmUnavailableError("对话模型未返回可用正文")
            return content
        except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
            raise LlmUnavailableError(f"对话模型不可用：{exc}") from exc


def build_llm_client() -> LlmClient:
    """按 ``llm_provider`` 装配对话模型客户端。"""
    if settings.llm_provider.lower() == "deepseek":
        if not settings.deepseek_api_key:
            raise LlmUnavailableError("DeepSeek API Key 未配置")
        return OpenAiCompatibleLlmClient(
            "https://api.deepseek.com/v1",
            settings.deepseek_model,
            api_key=settings.deepseek_api_key,
            timeout=settings.llm_timeout,
            provider="deepseek",
        )
    return OpenAiCompatibleLlmClient(
        settings.ollama_api_url,
        settings.model,
        timeout=settings.llm_timeout,
        provider="ollama",
    )
