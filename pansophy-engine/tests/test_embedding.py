"""T3.1 嵌入提供方测试：兜底确定性、不可用异常与韧性回退。"""
import pytest

from app.rag.embedding import (
    EmbeddingUnavailableError,
    HashFallbackEmbedder,
    OllamaEmbedder,
)
from app.rag.factory import ResilientEmbedder


def test_fallback_embedder_is_deterministic():
    embedder = HashFallbackEmbedder(dimensions=32)
    first = embedder.embed_query("计算机网络协议")
    second = embedder.embed_query("计算机网络协议")
    assert first == second
    assert len(first) == 32


def test_fallback_embedder_returns_fixed_dimension_for_batch():
    embedder = HashFallbackEmbedder(dimensions=16)
    vectors = embedder.embed_documents(["网络层", "传输层", "应用层"])
    assert len(vectors) == 3
    assert all(len(v) == 16 for v in vectors)


def test_fallback_embedder_empty_text_is_zero_vector():
    embedder = HashFallbackEmbedder(dimensions=8)
    assert embedder.embed_query("   ") == [0.0] * 8


def test_ollama_unavailable_raises():
    embedder = OllamaEmbedder("http://127.0.0.1:1", "nomic-embed-text:latest", timeout=0.2)
    with pytest.raises(EmbeddingUnavailableError):
        embedder.embed_query("连接应被拒绝")


def test_resilient_embedder_falls_back_on_unavailable():
    primary = OllamaEmbedder("http://127.0.0.1:1", "nomic-embed-text:latest", timeout=0.2)
    fallback = HashFallbackEmbedder(dimensions=16)
    resilient = ResilientEmbedder(primary, fallback)

    vector = resilient.embed_query("回退到兜底嵌入")

    assert resilient.degraded is True
    assert len(vector) == 16
