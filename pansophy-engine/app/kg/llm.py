"""对话大模型客户端（T2.2 / T3.4 / T6.1）：云端 OpenAI 兼容消息接口。

模型能力统一经云端 API 调用，不提供本地推理后端；端点、密钥与型号全部来自配置，
缺失或鉴权失败时抛 :class:`LlmUnavailableError` 并给出可定位的原因，由上层按降级
语义处理，不伪装成功。
"""
from __future__ import annotations

import re
from typing import Protocol, runtime_checkable

import httpx

from app.common.api_endpoint import v1_endpoint
from app.common.api_errors import describe_http_status
from app.config import settings


class LlmUnavailableError(RuntimeError):
    """对话模型不可达、鉴权失败、超时或响应不可用；上层据此降级，不把失败包装成成功。"""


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
    """云端 OpenAI 兼容 ``/v1/chat/completions`` 客户端。"""

    provider = "openai-compatible"

    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        api_key: str,
        timeout: float = 60.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._api_key = api_key
        self._timeout = timeout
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

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }

        try:
            response = httpx.post(
                v1_endpoint(self._base_url, "chat/completions"),
                json=payload,
                headers=headers,
                timeout=self._timeout,
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise LlmUnavailableError(
                describe_http_status(
                    exc.response.status_code,
                    credential="LLM_API_KEY",
                    subject="大模型 API ",
                )
            ) from exc
        except httpx.HTTPError as exc:
            raise LlmUnavailableError(f"大模型 API 连接失败：{exc}") from exc

        try:
            data = response.json()
            content = sanitize_llm_text(data["choices"][0]["message"]["content"])
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LlmUnavailableError(f"大模型 API 响应不可解析：{exc}") from exc
        if not content:
            raise LlmUnavailableError("大模型未返回可用正文（内容为空或被截断）")
        return content


def build_llm_client() -> LlmClient:
    """装配云端对话模型客户端；配置缺失时直接报错，不回退任何本地实现。"""
    missing = [name for name in settings.missing_model_config() if name.startswith("LLM_")]
    if missing:
        raise LlmUnavailableError(
            "云端大模型配置缺失：" + "、".join(missing)
            + "；请在 pansophy-engine/.env 中补齐后重启引擎"
        )
    return OpenAiCompatibleLlmClient(
        settings.llm_base_url,
        settings.llm_model,
        api_key=settings.llm_api_key,
        timeout=settings.llm_timeout,
    )
