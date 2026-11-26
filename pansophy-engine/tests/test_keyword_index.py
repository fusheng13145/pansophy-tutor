"""T3.2 BM25 关键词索引测试：分词、召回排序、归属过滤与重建清空。"""
import pytest

from app.rag.keyword_index import Bm25KeywordIndex, tokenize_keywords
from app.rag.models import EmbeddingRecord


def _record(record_id: str, text: str, course_id: int | None = None,
             chapter_id: int | None = None) -> EmbeddingRecord:
    return EmbeddingRecord(
        id=record_id, text=text, course_id=course_id,
        chapter_id=chapter_id, vector=[0.0] * 8,
    )


def test_tokenize_keeps_terms_and_drops_punctuation():
    tokens = tokenize_keywords("TCP、UDP 与 HTTP 协议！")
    assert "tcp" in tokens
    assert "udp" in tokens
    assert "http" in tokens
    assert "、" not in tokens and "！" not in tokens


def test_bm25_ranks_term_match_first():
    index = Bm25KeywordIndex()
    index.upsert_many([
        _record("1", "TCP 提供可靠的面向连接的传输"),
        _record("2", "UDP 提供不可靠的无连接传输"),
        _record("3", "HTTP 是应用层协议"),
    ])

    hits = index.search("TCP 可靠传输", k=3)

    assert hits[0].record.id == "1"
    assert hits[0].score >= hits[1].score


def test_search_filters_by_course_and_chapter():
    index = Bm25KeywordIndex()
    index.upsert_many([
        _record("1", "传输层 TCP 可靠连接", course_id=1, chapter_id=3),
        _record("2", "传输层 UDP 无连接", course_id=1, chapter_id=4),
        _record("3", "应用层 HTTP 协议", course_id=2, chapter_id=6),
    ])

    course_hits = index.search("传输层", course_id=1)
    assert {hit.record.id for hit in course_hits} == {"1", "2"}

    chapter_hits = index.search("传输层", course_id=1, chapter_id=4)
    assert [hit.record.id for hit in chapter_hits] == ["2"]


def test_empty_corpus_returns_no_hits():
    index = Bm25KeywordIndex()
    assert index.search("任意查询") == []


def test_rebuild_clear_and_size():
    index = Bm25KeywordIndex()
    index.upsert(_record("1", "物理层信号"))
    assert index.size() == 1

    index.rebuild([_record("2", "数据链路层"), _record("3", "网络层")])
    assert index.size() == 2
    assert index.search("数据链路层")[0].record.id == "2"

    index.clear()
    assert index.size() == 0
    assert index.search("网络层") == []
