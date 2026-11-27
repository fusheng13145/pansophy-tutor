"""嵌入向量化抽象（T3.1）：云端 OpenAI 兼容 ``/v1/embeddings`` 提供方。

模型能力统一经云端 API 调用，不提供本地推理后端，也不再用哈希占位向量兜底：
配置缺失、鉴权失败、服务不可达、条数不符或维度不一致时一律抛
:class:`EmbeddingUnavailableError`，由上层按不可用处理，不静默降级为非语义向量。
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

import httpx

from app.common.api_endpoint import v1_endpoint
from app.common.api_errors import describe_http_status


class EmbeddingUnavailableError(RuntimeError):
    """嵌入提供方不可达、鉴权失败、响应不可用或维度不一致。"""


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
    """云端 OpenAI 兼容嵌入提供方，按批提交并校验维度一致性。"""

    provider = "openai-compatible"

    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        api_key: str,
        timeout: float = 30.0,
        dimensions: int = 0,
        batch_size: int = 64,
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
                )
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
