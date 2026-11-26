"""T3.2 混合检索测试：RRF 融合去重、编排召回与课程归属过滤。"""
from app.rag.embedding import HashFallbackEmbedder
from app.rag.hybrid import HybridRetriever, rrf_fuse
from app.rag.keyword_index import Bm25KeywordIndex
from app.rag.models import EmbeddingRecord, SearchHit
from app.rag.vector_index import InMemoryVectorIndex


def _hit(record_id: str, score: float) -> SearchHit:
    return SearchHit(
        record=EmbeddingRecord(id=record_id, text=record_id, vector=[]),
        score=score,
    )


def _record(record_id: str, text: str, embedder: HashFallbackEmbedder,
            course_id: int | None = None, chapter_id: int | None = None) -> EmbeddingRecord:
    return EmbeddingRecord(
        id=record_id, text=text, course_id=course_id, chapter_id=chapter_id,
        vector=embedder.embed_query(text),
    )


def test_rrf_fuse_accumulates_multi_channel_hits_and_dedupes():
    keyword_hits = [_hit("A", 12.0), _hit("B", 8.0)]
    vector_hits = [_hit("B", 0.9), _hit("C", 0.8)]

    fused = rrf_fuse(keyword_hits, vector_hits, rrf_k=60, top_k=5)

    ids = [hit.record.id for hit in fused]
    # B 两路命中累加排首；向量路权重 0.6 高于关键词路 0.4，故 C（向量次席）先于 A（关键词首席）
    assert ids == ["B", "C", "A"]
    assert len(fused) == 3


def test_rrf_respects_top_k():
    keyword_hits = [_hit("A", 1.0), _hit("B", 1.0)]
    vector_hits = [_hit("C", 1.0), _hit("D", 1.0)]

    fused = rrf_fuse(keyword_hits, vector_hits, top_k=2)

    assert len(fused) == 2


def test_hybrid_retriever_records_in_scope():
    embedder = HashFallbackEmbedder(dimensions=16)
    keyword_index = Bm25KeywordIndex()
    vector_index = InMemoryVectorIndex()
    retriever = HybridRetriever(
        embedder, keyword_index, vector_index,
        retrieval_top_k=5, keyword_top_k=5, vector_top_k=5,
        rrf_k=60, keyword_weight=0.4, vector_weight=0.6,
    )

    records = [
        _record("1", "TCP 提供可靠的面向连接传输", embedder, course_id=1),
        _record("2", "UDP 提供不可靠的无连接传输", embedder, course_id=1),
        _record("3", "HTTP 是应用层协议", embedder, course_id=2),
    ]
    keyword_index.upsert_many(records)
    vector_index.upsert_many(records)

    all_hits = retriever.retrieve("传输层连接")
    assert {hit.record.id for hit in all_hits} == {"1", "2", "3"}

    scoped_hits = retriever.retrieve("传输层连接", course_id=1)
    assert {hit.record.id for hit in scoped_hits} == {"1", "2"}


def test_hybrid_retriever_top_k_truncation():
    embedder = HashFallbackEmbedder(dimensions=16)
    keyword_index = Bm25KeywordIndex()
    vector_index = InMemoryVectorIndex()
    retriever = HybridRetriever(
        embedder, keyword_index, vector_index,
        retrieval_top_k=2, keyword_top_k=5, vector_top_k=5,
        rrf_k=60, keyword_weight=0.4, vector_weight=0.6,
    )
    for i, text in enumerate(["物理层信号", "数据链路层帧", "网络层路由", "传输层端口"]):
        record = _record(str(i + 1), text, embedder)
        keyword_index.upsert(record)
        vector_index.upsert(record)

    hits = retriever.retrieve("网络协议")
    assert len(hits) <= 2
