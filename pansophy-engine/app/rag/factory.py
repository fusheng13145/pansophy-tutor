"""嵌入提供方装配：按配置构建云端 OpenAI 兼容嵌入器。

不保留本地实现或降级兜底分支：配置缺失时直接抛 :class:`EmbeddingUnavailableError`，
由上层按不可用处理，避免"接口返回 200 但召回已失效"的静默降级。
"""
from __future__ import annotations

from app.config import settings

from .embedding import Embedder, EmbeddingUnavailableError, OpenAiCompatibleEmbedder


def build_embedder() -> Embedder:
    """按 ``EMBEDDING_BASE_URL / EMBEDDING_API_KEY / EMBEDDING_MODEL`` 装配云端嵌入器。"""
    return OpenAiCompatibleEmbedder(
        settings.embedding_base_url,
        settings.embedding_model,
        api_key=settings.embedding_api_key,
        timeout=settings.embedding_timeout,
        dimensions=settings.embedding_dimensions,
        batch_size=settings.embedding_batch_size,
    )


__all__ = ["build_embedder", "Embedder", "EmbeddingUnavailableError"]
