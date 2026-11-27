"""嵌入提供方装配：默认云端，云端不可用时降级到本机 Ollama。

降级不是隐式兜底：两条通道都不可用才抛 :class:`EmbeddingUnavailableError`，避免
"接口返回 200 但召回已失效"的静默降级；两条通道维度必须一致，拒绝混维索引。
"""
from __future__ import annotations

import logging

from app.config import settings

from .embedding import (
    Embedder,
    EmbeddingUnavailableError,
    FallbackEmbedder,
    OpenAiCompatibleEmbedder,
)

logger = logging.getLogger('pansophy.engine.embedding.factory')


def _build_primary() -> OpenAiCompatibleEmbedder | None:
    missing = [
        name for name in settings.missing_primary_model_config()
        if name.startswith('EMBEDDING_')
    ]
    if missing:
        logger.warning('云端嵌入模型配置缺失：%s', '、'.join(missing))
        return None
    return OpenAiCompatibleEmbedder(
        settings.embedding_base_url,
        settings.embedding_model,
        api_key=settings.embedding_api_key,
        timeout=settings.embedding_timeout,
        dimensions=settings.embedding_dimensions,
        batch_size=settings.embedding_batch_size,
    )


def _build_fallback() -> OpenAiCompatibleEmbedder | None:
    if not settings.model_fallback_enabled:
        return None
    missing = [
        name for name in settings.missing_fallback_model_config()
        if name.startswith('OLLAMA_')
    ]
    if missing:
        logger.warning('Ollama 嵌入模型配置缺失：%s', '、'.join(missing))
        return None
    return OpenAiCompatibleEmbedder(
        settings.ollama_base_url,
        settings.ollama_embedding_model,
        api_key=settings.ollama_api_key or 'ollama',
        timeout=settings.ollama_embedding_timeout,
        dimensions=settings.embedding_dimensions,
        batch_size=settings.ollama_embedding_batch_size,
        provider='ollama',
    )


def build_embedder() -> Embedder:
    """按主 / 备配置装配嵌入器；仅剩一条通道时直接使用该通道。"""
    primary = _build_primary()
    fallback = _build_fallback()
    if primary and fallback:
        return FallbackEmbedder(primary, fallback)
    if primary or fallback:
        return primary or fallback
    raise EmbeddingUnavailableError(
        '嵌入模型通道均不可用：云端配置缺失或未启用 Ollama 降级；'
        '请在 pansophy-engine/.env 中补齐 EMBEDDING_* 或 OLLAMA_* 后重启引擎'
    )


__all__ = ["build_embedder", "Embedder", "EmbeddingUnavailableError"]
