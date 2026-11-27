"""对话大模型客户端（T2.2 / T3.4 / T6.1）：OpenAI 兼容消息接口。

默认走云端 API；云端不可用（网络、鉴权、余额、限流、5xx、响应不可解析）时可显式降级
到本机 Ollama 的 OpenAI 兼容端点，本地模型与端点全部来自配置。两条通道都失败时抛
:class:`LlmUnavailableError` 并给出可定位原因，由上层按降级语义处理，不伪装成功。
"""
from __future__ import annotations

import logging
import re
from typing import Protocol, runtime_checkable

import httpx

from app.common.api_endpoint import v1_endpoint
from app.common.api_errors import describe_http_status
from app.config import settings

logger = logging.getLogger('pansophy.engine.llm')


class LlmUnavailableError(RuntimeError):
    """对话模型不可达、鉴权失败、超时或响应不可用；上层据此降级，不把失败包装成成功。"""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code

    @property
    def fallback_eligible(self) -> bool:
        """请求本身非法（400/422）不切换通道；其余连接 / 鉴权 / 配额 / 5xx 均可降级。"""
        return self.status_code is None or self.status_code not in (400, 422)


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
    """OpenAI 兼容 ``/v1/chat/completions`` 客户端（云端或本机 Ollama 均可）。"""

    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        api_key: str,
        timeout: float = 60.0,
        provider: str = "openai-compatible",
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._api_key = api_key
        self._timeout = timeout
        self.model = model
        self.provider = provider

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
                ),
                status_code=exc.response.status_code,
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


class FallbackLlmClient:
    """默认云端、失败转本机 Ollama；记录实际成功的通道，便于问答返回 provider/model。"""

    def __init__(self, primary: LlmClient | None, fallback: LlmClient) -> None:
        self._primary = primary
        self._fallback = fallback
        self._active: LlmClient = primary or fallback

    @property
    def provider(self) -> str:
        return self._active.provider

    @property
    def model(self) -> str:
        return self._active.model

    def chat(
        self,
        messages: list[dict],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        primary_error: LlmUnavailableError | None = None
        if self._primary is not None:
            try:
                text = self._primary.chat(
                    messages, temperature=temperature, max_tokens=max_tokens
                )
            except LlmUnavailableError as exc:
                if not exc.fallback_eligible:
                    raise
                primary_error = exc
                logger.warning('云端对话模型不可用，切换本机 Ollama：%s', exc)
            else:
                self._active = self._primary
                return text

        try:
            text = self._fallback.chat(
                messages, temperature=temperature, max_tokens=max_tokens
            )
        except LlmUnavailableError as exc:
            if primary_error is None:
                raise
            raise LlmUnavailableError(
                f"云端与本地对话模型均不可用；云端：{primary_error}；本地：{exc}",
                status_code=exc.status_code,
            ) from exc
        self._active = self._fallback
        return text


def _build_primary() -> OpenAiCompatibleLlmClient | None:
    missing = [name for name in settings.missing_primary_model_config() if name.startswith('LLM_')]
    if missing:
        logger.warning('云端对话模型配置缺失：%s', '、'.join(missing))
        return None
    return OpenAiCompatibleLlmClient(
        settings.llm_base_url,
        settings.llm_model,
        api_key=settings.llm_api_key,
        timeout=settings.llm_timeout,
    )


def _build_fallback() -> OpenAiCompatibleLlmClient | None:
    if not settings.model_fallback_enabled:
        return None
    missing = [
        name for name in settings.missing_fallback_model_config()
        if name.startswith('OLLAMA_')
    ]
    if missing:
        logger.warning('Ollama 对话模型配置缺失：%s', '、'.join(missing))
        return None
    return OpenAiCompatibleLlmClient(
        settings.ollama_base_url,
        settings.ollama_llm_model,
        api_key=settings.ollama_api_key,
        timeout=settings.ollama_llm_timeout,
        provider='ollama',
    )


def build_llm_client() -> LlmClient:
    """装配对话模型：默认云端，云端配置缺失或调用失败时转本机 Ollama。"""
    primary = _build_primary()
    fallback = _build_fallback()
    if primary and fallback:
        return FallbackLlmClient(primary, fallback)
    if primary or fallback:
        return primary or fallback
    primary_missing = [
        name for name in settings.missing_primary_model_config() if name.startswith('LLM_')
    ]
    fallback_missing = settings.missing_fallback_model_config()
    detail = []
    if primary_missing:
        detail.append("云端缺失：" + "、".join(primary_missing))
    if fallback_missing:
        detail.append("Ollama 缺失：" + "、".join(fallback_missing))
    raise LlmUnavailableError(
        '对话模型通道均不可用：云端配置缺失或未启用 Ollama 降级'
        + ('（' + '；'.join(detail) + '）' if detail else '')
        + '；请在 pansophy-engine/.env 中补齐后重启引擎'
    )
