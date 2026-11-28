"""轻量候选重排测试（T6.2）：排序、截断与空输入。"""
from __future__ import annotations

from app.rag.models import EmbeddingRecord, SearchHit
from app.rag.rerank import LexicalReranker


def _hit(record_id: str, text: str, score: float = 0.01, section: str = "") -> SearchHit:
    return SearchHit(
        record=EmbeddingRecord(
            id=record_id, text=text, vector=[], meta={"doc": "教材.txt", "section": section}
        ),
        score=score,
    )


def test_lexical_reranker_promotes_term_coverage():
    hits = [
        _hit("rank1", "本章介绍网络体系结构。"),
        _hit("rank2", "TCP 通过序号、确认与重传保证可靠传输。"),
        _hit("rank3", "传输层提供端到端通信。"),
    ]

    ranked = LexicalReranker(top_k=2).rerank("TCP 如何保证可靠传输？", hits)

    assert [hit.record.id for hit in ranked] == ["rank2", "rank1"]


def test_lexical_reranker_uses_section_bonus_and_top_k():
    hits = [
        _hit("a", "序号与确认应答。", section="5.9 TCP 可靠传输"),
        _hit("b", "序号与确认应答。", section="1.1 概述"),
        _hit("c", "无关内容。"),
    ]

    ranked = LexicalReranker(top_k=1).rerank("TCP 可靠传输", hits)

    assert len(ranked) == 1
    assert ranked[0].record.id == "a"


def test_lexical_reranker_handles_empty_candidates():
    assert LexicalReranker().rerank("任意问题", []) == []
