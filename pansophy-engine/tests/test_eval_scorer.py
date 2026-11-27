"""T7.2 评测判分器测试：覆盖关键词覆盖、召回、拒答与溯源信号（纯函数，不触达模型/库）。"""
from eval.scorer import (
    coverage,
    is_refused,
    recall_at_k,
    score_answer,
    traceability_covered,
)


def test_coverage_counts_hit_keywords():
    answer = "TCP 面向连接、可靠，使用确认与超时重传；UDP 无连接、低开销。"
    keywords = ["面向连接", "可靠", "无连接", "低开销", "字节流"]
    # 前四项命中，"字节流"未命中 → 4/5
    assert coverage(answer, keywords) == 0.8


def test_coverage_normalizes_case_and_punctuation():
    assert coverage("TCP, 面向连接！", ["tcp", "面向连接"]) == 1.0
    assert coverage(None, ["x"]) == 0.0
    assert coverage("任意答案", []) == 0.0


def test_recall_at_k_merges_chunks():
    chunks = ["交换机根据 MAC 地址转发帧", "路由器依据路由表转发分组"]
    keywords = ["交换机", "路由器", "MAC 地址", "网关"]
    # 前三项命中，"网关"未命中 → 3/4
    assert recall_at_k(chunks, keywords) == 0.75
    assert recall_at_k(None, ["x"]) == 0.0


def test_is_refused_matches_conservative_phrases():
    assert is_refused("课程资料中未找到相关依据，不补充其他知识点。")
    assert is_refused("知识库中没有该内容。")
    assert not is_refused("TCP 通过确认与重传保证可靠性。")


def test_traceability_covered_requires_source_id():
    assert not traceability_covered(None)
    assert not traceability_covered([])
    assert not traceability_covered([{"evidence": "缺少 doc"}])
    assert traceability_covered([{"doc": "CS101.txt", "section": "传输层"}])


def test_score_answer_aggregates_signals():
    result = score_answer(
        "TCP 面向连接、可靠。",
        ["面向连接", "可靠", "滑动窗口"],
        chunks=["TCP 使用滑动窗口"],
        sources=[{"doc": "CS101.txt"}],
    )
    assert result["coverage"] == round(2 / 3, 4)
    assert result["recall_at_k"] == round(1 / 3, 4)
    assert result["refused"] is False
    assert result["traceable"] is True
