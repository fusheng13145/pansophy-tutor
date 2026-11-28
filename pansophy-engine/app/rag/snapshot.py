"""检索索引快照（T6.6 可复现性补强）：把分块与向量落成本地快照，供引擎重启后恢复。

首版检索索引是进程内内存实现；没有快照时，引擎重启会把“文档 READY、图谱在库”误表现成
“课程资料无依据”。本模块只负责快照的序列化 / 反序列化与从分块重建，索引装配仍由
:mod:`app.rag.index_store` 负责。

快照是运行时数据（`data/` 已在 .gitignore 中），不进入仓库；模型或向量维度变化时拒绝
加载，避免把不同嵌入空间的向量混用。快照损坏 / 不兼容只降级为“索引未就绪”，不阻断
引擎启动，也不伪装成检索成功。
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
from pathlib import Path
from typing import Iterable

from app.rag.models import EmbeddingRecord
from app.rag.vector_index import cosine_similarity

SNAPSHOT_VERSION = 1


class SnapshotError(Exception):
    """快照不可读、格式不合法或与当前嵌入配置不兼容。"""


def _header(model: str, dimensions: int) -> dict:
    return {
        "version": SNAPSHOT_VERSION,
        "embedding_model": model,
        "embedding_dimensions": dimensions,
        "record_count": 0,
    }


def save_snapshot(
    records: Iterable[EmbeddingRecord],
    path: str | Path,
    *,
    embedding_model: str,
    embedding_dimensions: int,
) -> int:
    """原子写入快照；返回写入条数。目录不存在时自动创建。"""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    items = [record.model_dump(mode="json") for record in records]
    document = _header(embedding_model, embedding_dimensions)
    document["record_count"] = len(items)
    document["records"] = items

    temporary = target.with_suffix(target.suffix + ".tmp")
    with gzip.open(temporary, "wt", encoding="utf-8") as handle:
        json.dump(document, handle, ensure_ascii=False, separators=(",", ":"))
    os.replace(temporary, target)
    return len(items)


def load_snapshot(
    path: str | Path,
    *,
    embedding_model: str,
    embedding_dimensions: int,
) -> list[EmbeddingRecord]:
    """读取快照并校验模型 / 维度；不兼容或损坏统一抛 :class:`SnapshotError`。"""
    target = Path(path)
    if not target.exists():
        return []
    try:
        with gzip.open(target, "rt", encoding="utf-8") as handle:
            document = json.load(handle)
    except (OSError, ValueError) as exc:
        raise SnapshotError(f"快照读取失败：{exc}") from exc

    if not isinstance(document, dict) or document.get("version") != SNAPSHOT_VERSION:
        raise SnapshotError("快照版本不受支持")
    if document.get("embedding_model") != embedding_model:
        raise SnapshotError(
            f"快照嵌入模型为 {document.get('embedding_model')!r}，当前为 {embedding_model!r}"
        )
    if int(document.get("embedding_dimensions") or 0) != int(embedding_dimensions):
        raise SnapshotError(
            f"快照向量维度为 {document.get('embedding_dimensions')}，当前为 {embedding_dimensions}"
        )

    raw_records = document.get("records")
    if not isinstance(raw_records, list):
        raise SnapshotError("快照缺少 records 列表")
    records: list[EmbeddingRecord] = []
    for raw in raw_records:
        try:
            record = EmbeddingRecord.model_validate(raw)
        except Exception as exc:  # noqa: BLE001 - 单条坏数据按快照损坏处理
            raise SnapshotError(f"快照记录不合法：{exc}") from exc
        if not record.vector:
            raise SnapshotError(f"快照记录 {record.id} 缺少向量")
        if len(record.vector) != embedding_dimensions:
            raise SnapshotError(
                f"快照记录 {record.id} 向量维度为 {len(record.vector)}，期望 {embedding_dimensions}"
            )
        # 轻量自检：同维零向量无意义，避免损坏数据污染检索。
        if cosine_similarity(record.vector, record.vector) == 0.0:
            raise SnapshotError(f"快照记录 {record.id} 为零向量")
        records.append(record)
    if int(document.get("record_count") or 0) != len(records):
        raise SnapshotError("快照记录数与声明不一致")
    return records


def records_from_chunks(chunks: Iterable[dict], embedder) -> list[EmbeddingRecord]:
    """由 MySQL `document_chunks` 导出条目重建可检索记录（与 ingest 的 ID 口径一致）。

    期望字段：``doc``、``content``、``chunk_index``，可选 ``section`` / ``source_ref`` /
    ``course_id`` / ``chapter_id`` / ``course_ref``。``source_ref`` 形如
    ``文件名#章节标题``，用于补齐分块章节。
    """
    items = list(chunks)
    texts = [str(item.get("content") or "") for item in items]
    if not texts:
        return []
    vectors = embedder.embed_documents(texts)
    records: list[EmbeddingRecord] = []
    for item, text, vector in zip(items, texts, vectors):
        doc = str(item.get("doc") or item.get("file_name") or "未命名")
        chunk_index = int(item.get("chunk_index") or 0)
        source_ref = str(item.get("source_ref") or "")
        section = str(item.get("section") or "")
        if not section and "#" in source_ref:
            section = source_ref.split("#", 1)[1]
        records.append(
            EmbeddingRecord(
                id=f"doc:{doc}:chunk:{chunk_index}",
                text=text,
                course_id=item.get("course_id"),
                chapter_id=item.get("chapter_id"),
                vector=vector,
                meta={
                    "doc": doc,
                    "section": section,
                    "chunk_index": str(chunk_index),
                    "course_ref": str(item.get("course_ref") or ""),
                },
            )
        )
    return records


def _read_jsonl(path: str | Path) -> list[dict]:
    rows: list[dict] = []
    with Path(path).open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def main() -> int:
    """从分块 JSONL 重建快照：`python -m app.rag.snapshot --jsonl chunks.jsonl`。"""
    from app.config import settings
    from app.rag.index_store import get_embedder

    parser = argparse.ArgumentParser(description="从 document_chunks 导出重建检索快照")
    parser.add_argument("--jsonl", required=True, help="每行一个分块对象")
    parser.add_argument("--path", default=settings.index_snapshot_path)
    args = parser.parse_args()

    chunks = _read_jsonl(args.jsonl)
    records = records_from_chunks(chunks, get_embedder())
    count = save_snapshot(
        records,
        args.path,
        embedding_model=settings.embedding_model,
        embedding_dimensions=settings.embedding_dimensions,
    )
    print(f"snapshot written: {args.path} ({count} records)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
