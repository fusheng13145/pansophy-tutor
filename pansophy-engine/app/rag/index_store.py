"""进程内共享的嵌入器与检索索引单例。

ingest 灌入与问答检索必须落在同一批索引实例上，否则灌入的分块无法被问答召回。
首版为单进程内存实现，索引在进程生命周期内复用；测试可调用 :func:`reset_indexes`
隔离状态。后续接入独立向量库 / 全文引擎时，仅替换本模块的装配实现，上层协议不变。
"""
from __future__ import annotations

from app.rag.embedding import Embedder
from app.rag.factory import build_embedder
from app.rag.keyword_index import Bm25KeywordIndex, KeywordIndex
from app.rag.vector_index import InMemoryVectorIndex, VectorIndex

_embedder: Embedder | None = None
_keyword_index: KeywordIndex | None = None
_vector_index: VectorIndex | None = None


def get_embedder() -> Embedder:
    """返回跨请求复用的嵌入器（降级状态随之保留）。"""
    global _embedder
    if _embedder is None:
        _embedder = build_embedder()
    return _embedder


def get_keyword_index() -> KeywordIndex:
    """返回跨请求复用的关键词索引。"""
    global _keyword_index
    if _keyword_index is None:
        _keyword_index = Bm25KeywordIndex()
    return _keyword_index


def get_vector_index() -> VectorIndex:
    """返回跨请求复用的向量索引。"""
    global _vector_index
    if _vector_index is None:
        _vector_index = InMemoryVectorIndex()
    return _vector_index


def reset_indexes() -> None:
    """清空单例，供测试隔离；生产链路不调用。"""
    global _embedder, _keyword_index, _vector_index
    _embedder = None
    _keyword_index = None
    _vector_index = None
