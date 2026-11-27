"""嵌入向量化抽象（T3.1）：OpenAI 兼容 ``/v1/embeddings`` 提供方。

默认走云端 API；云端不可用时可显式降级到本机 Ollama（同协议、独立嵌入模型）。
不使用哈希占位向量兜底：两条通道都失败、条数不符或维度不一致时一律抛
:class:`EmbeddingUnavailableError`，由上层按不可用处理。
"""
from __future__ import annotations

import logging
from typing import Protocol, runtime_checkable

import httpx

from app.common.api_endpoint import v1_endpoint
from app.common.api_errors import describe_http_status

logger = logging.getLogger('pansophy.engine.embedding')


class EmbeddingUnavailableError(RuntimeError):
    """嵌入提供方不可达、鉴权失败、响应不可用或维度不一致。"""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code

    @property
    def fallback_eligible(self) -> bool:
        """请求本身非法（400/422）不切换通道；其余连接 / 鉴权 / 配额 / 5xx 均可降级。"""
        return self.status_code is None or self.status_code not in (400, 422)


@runtime_checkable
class Embedder(Protocol):
    """嵌入提供方统一接口：文本 → 固定维度向量。"""

    provider: str

    @property
    def dimensions(self) -> int:
        """向量维度；尚未由响应确定时返回 0。"""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """批量编码文档文本。"""

    def embed_query(self, text: str) -> list[float]:
        """编码单条查询文本。"""


class OpenAiCompatibleEmbedder:
    """OpenAI 兼容嵌入提供方，按批提交并校验维度一致性（云端或本机 Ollama 均可）。"""

    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        api_key: str,
        timeout: float = 30.0,
        dimensions: int = 0,
        batch_size: int = 64,
        provider: str = "openai-compatible",
    ) -> None:
        missing = [
            name
            for name, value in (
                ("EMBEDDING_BASE_URL", base_url),
                ("EMBEDDING_API_KEY", api_key),
                ("EMBEDDING_MODEL", model),
            )
            if not value
        ]
        if missing:
            raise EmbeddingUnavailableError(
                "云端嵌入配置缺失：" + "、".join(missing)
                + "；请在 pansophy-engine/.env 中补齐后重启引擎"
            )
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._api_key = api_key
        self._timeout = timeout
        self._dimensions = dimensions or 0
        self._batch_size = max(1, batch_size)
        self.provider = provider

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            vectors.extend(self._post(texts[start : start + self._batch_size]))
        self._assert_dimension(vectors)
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]

    def _post(self, texts: list[str]) -> list[list[float]]:
        payload = {"model": self._model, "input": texts}
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }
        try:
            response = httpx.post(
                v1_endpoint(self._base_url, "embeddings"),
                json=payload,
                headers=headers,
                timeout=self._timeout,
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise EmbeddingUnavailableError(
                describe_http_status(
                    exc.response.status_code,
                    credential="EMBEDDING_API_KEY",
                    subject="嵌入 API ",
                ),
                status_code=exc.response.status_code,
            ) from exc
        except httpx.HTTPError as exc:
            raise EmbeddingUnavailableError(f"嵌入 API 连接失败：{exc}") from exc

        try:
            items = response.json().get("data")
        except (ValueError, AttributeError) as exc:
            raise EmbeddingUnavailableError(f"嵌入 API 响应不可解析：{exc}") from exc
        if not isinstance(items, list) or not items:
            raise EmbeddingUnavailableError("嵌入 API 响应缺少 data 字段")

        vectors: list[list[float]] = []
        for item in items:
            embedding = item.get("embedding") if isinstance(item, dict) else None
            if not isinstance(embedding, list) or not embedding:
                raise EmbeddingUnavailableError("嵌入 API 返回空向量")
            vectors.append([float(value) for value in embedding])
        if len(vectors) != len(texts):
            raise EmbeddingUnavailableError(
                f"嵌入 API 返回条数与请求不一致：请求 {len(texts)} 条，返回 {len(vectors)} 条"
            )
        return vectors

    def _assert_dimension(self, vectors: list[list[float]]) -> None:
        """声明维度与实测维度不一致时直接报错：混维会让余弦相似度失去意义。"""
        actual = len(vectors[0])
        if self._dimensions and actual != self._dimensions:
            raise EmbeddingUnavailableError(
                f"嵌入维度与配置不一致：EMBEDDING_DIMENSIONS={self._dimensions}，模型返回 {actual} 维；"
                "请对齐配置后重建索引"
            )
        if not self._dimensions:
            self._dimensions = actual


class FallbackEmbedder:
    """默认云端、失败转本机 Ollama；两条通道维度必须一致，否则拒绝混用。"""

    def __init__(self, primary: Embedder | None, fallback: Embedder) -> None:
        if (
            primary is not None
            and primary.dimensions
            and fallback.dimensions
            and primary.dimensions != fallback.dimensions
        ):
            raise EmbeddingUnavailableError(
                f"主用与 Ollama 嵌入维度不一致：{primary.dimensions} vs {fallback.dimensions}；"
                "混维会让余弦相似度失去意义，请对齐后重建索引"
            )
        self._primary = primary
        self._fallback = fallback
        self._active: Embedder = primary or fallback

    @property
    def provider(self) -> str:
        return self._active.provider

    @property
    def dimensions(self) -> int:
        return self._active.dimensions

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        primary_error: EmbeddingUnavailableError | None = None
        if self._primary is not None:
            try:
                vectors = self._primary.embed_documents(texts)
            except EmbeddingUnavailableError as exc:
                if not exc.fallback_eligible:
                    raise
                primary_error = exc
                logger.warning('云端嵌入不可用，切换本机 Ollama：%s', exc)
            else:
                self._active = self._primary
                return vectors

        try:
            vectors = self._fallback.embed_documents(texts)
        except EmbeddingUnavailableError as exc:
            if primary_error is None:
                raise
            raise EmbeddingUnavailableError(
                f"云端与本地嵌入均不可用；云端：{primary_error}；本地：{exc}",
                status_code=exc.status_code,
            ) from exc
        self._active = self._fallback
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]

