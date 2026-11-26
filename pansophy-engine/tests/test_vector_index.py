"""T3.1 向量索引测试：余弦相似度、召回排序、重建与清空。"""
import pytest

from app.rag.embedding import HashFallbackEmbedder
from app.rag.models import EmbeddingRecord
from app.rag.vector_index import InMemoryVectorIndex, cosine_similarity


def _record(record_id: str, text: str, embedder: HashFallbackEmbedder) -> EmbeddingRecord:
    return EmbeddingRecord(id=record_id, text=text, vector=embedder.embed_query(text))


def test_cosine_same_vector_is_one():
    vector = [1.0, 0.0]
    assert cosine_similarity(vector, vector) == pytest.approx(1.0)


def test_cosine_orthogonal_is_zero():
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)


def test_search_ranks_more_similar_first():
    embedder = HashFallbackEmbedder(dimensions=32)
    index = InMemoryVectorIndex()
    texts = ["物理层信号传输", "传输层端到端连接", "应用层HTTP协议"]
    index.upsert_many([_record(str(i), text, embedder) for i, text in enumerate(texts)])

    hits = index.search(embedder.embed_query("传输层连接"), k=2)

    assert len(hits) == 2
    assert hits[0].record.text == "传输层端到端连接"
    assert hits[0].score >= hits[1].score


def test_rebuild_replaces_existing_records():
    embedder = HashFallbackEmbedder(dimensions=16)
    index = InMemoryVectorIndex()
    index.upsert(_record("old-1", "旧文档", embedder))

    index.rebuild([_record("new-1", "新文档甲", embedder), _record("new-2", "新文档乙", embedder)])

    assert index.size() == 2
    assert index.search(embedder.embed_query("新文档甲"), k=5)[0].record.id == "new-1"


def test_clear_resets_index():
    embedder = HashFallbackEmbedder(dimensions=16)
    index = InMemoryVectorIndex()
    index.upsert(_record("1", "条目", embedder))
    index.clear()
    assert index.size() == 0
    assert index.search(embedder.embed_query("条目")) == []


def test_min_score_filters_low_similarity():
    embedder = HashFallbackEmbedder(dimensions=16)
    index = InMemoryVectorIndex()
    index.upsert(_record("1", "任意文本", embedder))

    hits = index.search([0.0] * 16, min_score=0.99)
    assert hits == []
