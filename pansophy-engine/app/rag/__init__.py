"""检索域：嵌入向量化、关键词索引与混合检索（T3.1 / T3.2）。"""
from .embedding import (
    EmbeddingUnavailableError,
    Embedder,
    HashFallbackEmbedder,
    OllamaEmbedder,
)
from .factory import build_embedder
from .hybrid import HybridRetriever, rrf_fuse
from .keyword_index import Bm25KeywordIndex, KeywordIndex, tokenize_keywords
from .models import EmbeddingRecord, SearchHit
from .vector_index import InMemoryVectorIndex, VectorIndex, cosine_similarity
from .graph_context import GraphContext, GraphContextBuilder, match_nodes
from .context import assemble_messages, extract_citations, graph_block

__all__ = [
    "EmbeddingUnavailableError",
    "Embedder",
    "HashFallbackEmbedder",
    "OllamaEmbedder",
    "build_embedder",
    "HybridRetriever",
    "rrf_fuse",
    "Bm25KeywordIndex",
    "KeywordIndex",
    "tokenize_keywords",
    "EmbeddingRecord",
    "SearchHit",
    "InMemoryVectorIndex",
    "VectorIndex",
    "cosine_similarity",
    "GraphContext",
    "GraphContextBuilder",
    "match_nodes",
    "assemble_messages",
    "extract_citations",
    "graph_block",
]
