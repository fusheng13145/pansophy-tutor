"""进程内共享的嵌入器与检索索引单例。

ingest 灌入与问答检索必须落在同一批索引实例上，否则灌入的分块无法被问答召回。
首版为单进程内存实现，索引在进程生命周期内复用；为满足重启后可复现，启动时从本地
快照恢复（:mod:`app.rag.snapshot`），并在每次入库后原子刷新快照。后续接入独立向量库 /
全文引擎时，仅替换本模块的装配实现，上层协议不变。
"""
from __future__ import annotations

import logging
from pathlib import Path

from app.config import settings
from app.rag.embedding import Embedder
from app.rag.factory import build_embedder
from app.rag.keyword_index import Bm25KeywordIndex, KeywordIndex
from app.rag.snapshot import SnapshotError, load_snapshot, save_snapshot
from app.rag.vector_index import InMemoryVectorIndex, VectorIndex

logger = logging.getLogger("pansophy.rag.index")

_embedder: Embedder | None = None
_keyword_index: KeywordIndex | None = None
_vector_index: VectorIndex | None = None
_snapshot_error: str | None = None
_snapshot_loaded: int = 0


class IndexNotReadyError(Exception):
    """检索索引未加载（空索引）；不能把“索引不可用”伪装成“课程资料无依据”。"""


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


def is_index_ready() -> bool:
    """是否至少有一条可检索记录。"""
    return get_vector_index().size() > 0 and get_keyword_index().size() > 0


def index_status() -> dict:
    """供健康检查与启动日志使用的索引状态；不包含向量或正文。"""
    return {
        "ready": is_index_ready(),
        "records": get_vector_index().size(),
        "snapshot_loaded": _snapshot_loaded,
        "snapshot_error": _snapshot_error,
    }


def restore_indexes(path: str | Path | None = None) -> int:
    """从快照恢复关键词 / 向量双索引；失败只记录状态并返回 0，不阻断启动。"""
    global _snapshot_error, _snapshot_loaded
    if not settings.index_snapshot_enabled:
        _snapshot_error = "索引快照已关闭"
        return 0
    target = Path(path or settings.index_snapshot_path)
    try:
        records = load_snapshot(
            target,
            embedding_model=settings.embedding_model,
            embedding_dimensions=settings.embedding_dimensions,
        )
    except (SnapshotError, OSError) as exc:
        _snapshot_error = str(exc)
        logger.warning("索引快照恢复失败：%s（路径=%s）", exc, target)
        return 0
    if not records:
        _snapshot_error = None
        logger.info("未发现索引快照：%s；等待首次入库", target)
        return 0

    get_keyword_index().rebuild(records)
    get_vector_index().rebuild(records)
    _snapshot_error = None
    _snapshot_loaded = len(records)
    logger.info("索引快照已恢复：%s（%s 条）", target, len(records))
    return len(records)


def persist_indexes(path: str | Path | None = None) -> int:
    """把当前向量索引记录原子写回快照；失败不向上抛，避免影响已成功的入库。"""
    global _snapshot_error
    if not settings.index_snapshot_enabled:
        return 0
    records = get_vector_index().records()
    if not records:
        return 0
    target = Path(path or settings.index_snapshot_path)
    try:
        count = save_snapshot(
            records,
            target,
            embedding_model=settings.embedding_model,
            embedding_dimensions=settings.embedding_dimensions,
        )
    except OSError as exc:
        _snapshot_error = str(exc)
        logger.warning("索引快照写入失败：%s（路径=%s）", exc, target)
        return 0
    _snapshot_error = None
    logger.info("索引快照已写入：%s（%s 条）", target, count)
    return count


def delete_document(doc_name: str) -> int:
    """按文档名删除双索引中的记录并刷新快照；返回删除条数。"""
    removed = get_vector_index().delete_by_doc(doc_name)
    get_keyword_index().delete_by_doc(doc_name)
    if removed:
        persist_indexes()
    return removed


def reset_indexes() -> None:
    """清空单例，供测试隔离；生产链路不调用。"""
    global _embedder, _keyword_index, _vector_index, _snapshot_error, _snapshot_loaded
    _embedder = None
    _keyword_index = None
    _vector_index = None
    _snapshot_error = None
    _snapshot_loaded = 0
