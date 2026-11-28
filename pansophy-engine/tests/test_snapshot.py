"""索引快照与重启恢复测试（T6.6 可复现性）：不依赖 MySQL / 模型 / Neo4j。"""
from __future__ import annotations

import pytest

from app.rag.index_store import (
    IndexNotReadyError,
    get_keyword_index,
    get_vector_index,
    index_status,
    is_index_ready,
    persist_indexes,
    reset_indexes,
    restore_indexes,
)
from app.rag.models import EmbeddingRecord
from app.rag.snapshot import SnapshotError, load_snapshot, records_from_chunks, save_snapshot


def _record(record_id: str, vector: list[float]) -> EmbeddingRecord:
    return EmbeddingRecord(
        id=record_id,
        text=f"课程片段 {record_id}",
        course_id=1,
        chapter_id=None,
        vector=vector,
        meta={"doc": "教材.txt", "section": "1.1", "chunk_index": record_id},
    )


def test_snapshot_roundtrip(tmp_path):
    path = tmp_path / "index.json.gz"
    records = [_record("a", [1.0, 0.0]), _record("b", [0.0, 1.0])]

    count = save_snapshot(records, path, embedding_model="test-model", embedding_dimensions=2)
    loaded = load_snapshot(path, embedding_model="test-model", embedding_dimensions=2)

    assert count == 2
    assert [record.id for record in loaded] == ["a", "b"]
    assert loaded[0].meta["doc"] == "教材.txt"


def test_snapshot_rejects_model_or_dimension_mismatch(tmp_path):
    path = tmp_path / "index.json.gz"
    save_snapshot([_record("a", [1.0, 0.0])], path,
                  embedding_model="test-model", embedding_dimensions=2)

    with pytest.raises(SnapshotError, match="嵌入模型"):
        load_snapshot(path, embedding_model="other-model", embedding_dimensions=2)
    with pytest.raises(SnapshotError, match="向量维度"):
        load_snapshot(path, embedding_model="test-model", embedding_dimensions=3)


def test_snapshot_missing_returns_empty(tmp_path):
    assert load_snapshot(tmp_path / "absent.gz",
                         embedding_model="test-model", embedding_dimensions=2) == []


def test_corrupt_snapshot_does_not_raise_from_restore(tmp_path, monkeypatch):
    path = tmp_path / "index.json.gz"
    path.write_bytes(b"not gzip")
    monkeypatch.setattr("app.config.settings.index_snapshot_path", str(path))
    reset_indexes()

    assert restore_indexes() == 0
    assert is_index_ready() is False
    assert "快照读取失败" in index_status()["snapshot_error"]


def test_restore_and_persist_indexes(tmp_path, monkeypatch):
    path = tmp_path / "index.json.gz"
    records = [_record("a", [1.0, 0.0]), _record("b", [0.0, 1.0])]
    save_snapshot(records, path, embedding_model="test-model", embedding_dimensions=2)
    monkeypatch.setattr("app.config.settings.index_snapshot_path", str(path))
    monkeypatch.setattr("app.config.settings.embedding_model", "test-model")
    monkeypatch.setattr("app.config.settings.embedding_dimensions", 2)
    reset_indexes()

    assert restore_indexes() == 2
    assert is_index_ready() is True
    assert get_keyword_index().size() == 2
    assert get_vector_index().size() == 2

    get_vector_index().upsert(_record("c", [1.0, 1.0]))
    get_keyword_index().upsert(_record("c", [1.0, 1.0]))
    assert persist_indexes() == 3
    assert load_snapshot(path, embedding_model="test-model", embedding_dimensions=2)[-1].id == "c"


def test_records_from_chunks_uses_stable_ids():
    class _Embedder:
        def embed_documents(self, texts):
            return [[1.0, 0.0] for _ in texts]

    records = records_from_chunks(
        [{"doc": "第1章.txt", "chunk_index": 2, "content": "TCP 可靠传输",
          "source_ref": "第1章.txt#1.3", "course_id": 1}],
        _Embedder(),
    )

    assert records[0].id == "doc:第1章.txt:chunk:2"
    assert records[0].meta["section"] == "1.3"
    assert records[0].course_id == 1


def test_index_not_ready_error_is_explicit():
    """空索引不能被解释为“课程资料没有依据”。"""
    from app.rag.qa import QaService

    class _Retriever:
        def retrieve(self, *args, **kwargs):
            return []

    class _Graph:
        def build(self, *args, **kwargs):
            from app.rag.graph_context import GraphContext
            return GraphContext()

    class _Llm:
        provider = "fake"
        model = "fake"
        def chat(self, *args, **kwargs):
            return "不应被调用"

    service = QaService(_Retriever(), _Graph(), _Llm(), index_ready=lambda: False)
    with pytest.raises(IndexNotReadyError, match="索引"):
        service.answer("TCP 如何保证可靠传输？", course_ref="CS101")
