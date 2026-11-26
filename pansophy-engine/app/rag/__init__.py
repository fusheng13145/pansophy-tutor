"""检索域：嵌入向量化与向量索引（T3.1）。"""
from .embedding import (
    EmbeddingUnavailableError,
    Embedder,
    HashFallbackEmbedder,
    OllamaEmbedder,
)
from .factory import build_embedder
from .models import EmbeddingRecord, SearchHit
from .vector_index import InMemoryVectorIndex, VectorIndex, cosine_similarity

__all__ = [
    "EmbeddingUnavailableError",
    "Embedder",
    "HashFallbackEmbedder",
    "OllamaEmbedder",
    "build_embedder",
    "EmbeddingRecord",
    "SearchHit",
    "InMemoryVectorIndex",
    "VectorIndex",
    "cosine_similarity",
]
