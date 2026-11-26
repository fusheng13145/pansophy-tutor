"""嵌入提供方装配：按配置选择主提供方，auto 模式下主提供方不可用回退兜底。"""
from __future__ import annotations

from app.config import settings

from .embedding import (
    EmbeddingUnavailableError,
    Embedder,
    HashFallbackEmbedder,
    OllamaEmbedder,
)


class ResilientEmbedder:
    """主提供方失败时透明回退兜底嵌入；触发回退后整体标记 ``degraded``。"""

    def __init__(self, primary: Embedder, fallback: Embedder) -> None:
        self._primary = primary
        self._fallback = fallback
        self.degraded = False
        self.provider = f"{primary.provider}+fallback"

    @property
    def dimensions(self) -> int:
        return self._fallback.dimensions if self.degraded else self._primary.dimensions

    def _invoke(self, method: str, *args: list[str] | str):
        try:
            return getattr(self._primary, method)(*args)  # type: ignore[operator]
        except EmbeddingUnavailableError:
            self.degraded = True
            return getattr(self._fallback, method)(*args)  # type: ignore[operator]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._invoke("embed_documents", texts)

    def embed_query(self, text: str) -> list[float]:
        return self._invoke("embed_query", text)


def _ollama() -> OllamaEmbedder:
    return OllamaEmbedder(
        base_url=settings.ollama_api_url,
        model=settings.embeddings_model,
        timeout=settings.embedding_timeout,
    )


def build_embedder() -> Embedder:
    """根据 ``embedding_provider`` 装配嵌入提供方。

    - ``ollama``：仅本地 Ollama，不可用直接抛 :class:`EmbeddingUnavailableError`；
    - ``auto``：Ollama 优先，不可用回退哈希兜底并标记降级；
    - ``fallback``（默认）：确定性哈希占位向量，非语义嵌入。
    """
    provider = settings.embedding_provider.lower()
    if provider == "ollama":
        return _ollama()
    if provider == "auto":
        return ResilientEmbedder(_ollama(), HashFallbackEmbedder(settings.embedding_dimensions))
    return HashFallbackEmbedder(settings.embedding_dimensions)
