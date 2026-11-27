"""问答评测编排测试：知识题/拒答题分流判分、汇总口径与报告结构（离线注入）。"""
from eval.client import QaCallError
from eval.runner import evaluate, summarize, write_report


def knowledge_question() -> dict:
    return {
        "id": "CN-K", "category": "knowledge", "domain": "传输层", "difficulty": "medium",
        "question": "TCP 如何保证可靠？", "keywords": ["确认", "重传", "滑动窗口"],
    }


def refusal_question() -> dict:
    return {
        "id": "CN-R", "category": "refusal", "domain": "课程外", "difficulty": "easy",
        "question": "量子纠错？", "keywords": ["未找到相关依据", "课程资料"],
    }


def test_knowledge_answer_scores_keywords_and_trace():
    def ask(_: str) -> dict:
        return {
            "answer": "TCP 通过确认、重传与滑动窗口保证可靠传输。",
            "sources": [{"doc": "计算机网络（第八版）", "section": "§5.6"}],
            "hits": [{"text": "TCP 使用确认与重传"}, {"text": "滑动窗口控制发送"}],
            "mode": "FULL", "model": "fake",
        }

    rows = evaluate([knowledge_question()], ask)
    row = rows[0]
    assert row["coverage"] == 1.0
    assert row["recall_at_k"] == 1.0
    assert row["correct"] is None
    assert row["traceable"] is True


def test_refusal_answer_is_scored_by_honest_refusal_only():
    def ask(_: str) -> dict:
        return {"answer": "课程资料中未找到相关依据。", "sources": [], "hits": []}

    row = evaluate([refusal_question()], ask)[0]
    assert row["coverage"] is None
    assert row["recall_at_k"] is None
    assert row["refused"] is True
    assert row["correct"] is True


def test_refusal_with_fabricated_answer_is_incorrect():
    def ask(_: str) -> dict:
        return {"answer": "表面码通过测量稳定子实现纠错，步骤如下……", "sources": [], "hits": []}

    summary = summarize(evaluate([refusal_question()], ask))
    assert summary["refusal_accuracy"] == 0.0
    assert summary["refused_rate"] == 0.0


def test_call_error_keeps_batch_going_and_isolates_denominators():
    questions = [
        {**knowledge_question(), "id": "CN-A"},
        {**knowledge_question(), "id": "CN-B", "question": "q2"},
    ]

    def ask(question: str) -> dict:
        if question.endswith("q2"):
            return {"answer": "确认与重传", "sources": [{"doc": "d"}], "hits": []}
        raise QaCallError("model unavailable", code=503)

    rows = evaluate(questions, ask)
    assert rows[0]["error_type"] == "QaCallError"
    summary = summarize(rows)
    assert summary["errors"] == 1
    assert summary["answered"] == 1
    assert summary["coverage"] == round(2 / 3, 4)


def test_summarize_separates_knowledge_and_refusal_domains():
    rows = [
        {"category": "knowledge", "domain": "传输层", "coverage": 1.0, "recall_at_k": 1.0,
         "refused": False, "correct": None, "traceable": True, "latency_ms": 10},
        {"category": "knowledge", "domain": "传输层", "coverage": 0.5, "recall_at_k": 0.5,
         "refused": False, "correct": None, "traceable": False, "latency_ms": 20},
        {"category": "refusal", "domain": "课程外", "coverage": None, "recall_at_k": None,
         "refused": True, "correct": True, "traceable": False, "latency_ms": 30},
        {"category": "refusal", "domain": "课程外", "error_type": "X", "error": "boom", "latency_ms": 5},
    ]
    summary = summarize(rows)
    assert summary["knowledge"] == 2
    assert summary["refusal"] == 1
    assert summary["coverage"] == 0.75
    assert summary["refusal_accuracy"] == 1.0
    assert summary["errors"] == 1
    assert summary["by_domain"]["课程外"]["coverage"] is None


def test_report_has_summary_and_per_domain_tables(tmp_path):
    document = {
        "meta": {"tag": "offline", "dataset": "qa_dataset.jsonl"},
        "summary": {
            "total": 4, "knowledge": 2, "refusal": 1, "coverage": 0.8, "recall_at_k": 0.6,
            "refused_rate": 0.25, "refusal_accuracy": 1.0, "traceable_rate": 0.75, "errors": 1,
            "by_domain": {
                "传输层": {"total": 2, "answered": 2, "coverage": 0.8},
                "课程外": {"total": 1, "answered": 1, "coverage": None},
            },
        },
    }
    out = write_report([document], tmp_path / "report.md")
    text = out.read_text(encoding="utf-8")
    assert "| offline | 4 | 2 | 1 | 0.8 | 0.6 | 0.25 | 1.0 | 0.75 | 1 |" in text
    assert "| offline | 传输层 | 2 | 0.8 |" in text
    assert "LLM-as-judge" in text
