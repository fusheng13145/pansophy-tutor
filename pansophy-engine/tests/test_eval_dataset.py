"""评测集测试：结构校验、题型约束、分布统计与要点自检。"""
import json

import pytest

from eval.dataset import (
    DEFAULT_DATASET,
    DOMAINS,
    DatasetError,
    audit,
    dataset_digest,
    distribution,
    load_dataset,
    ready_questions,
)
from eval.scorer import coverage


def test_seed_dataset_covers_all_domains_and_categories():
    rows = load_dataset(DEFAULT_DATASET)
    stats = distribution(rows)
    assert stats["total"] == 21
    assert stats["categories"] == {"knowledge": 19, "refusal": 2}
    assert set(DOMAINS).issubset(stats["domains"])
    assert stats["missing_domains"] == []
    assert stats["domains"]["课程外"] == 2
    assert audit(rows) == []
    assert len(dataset_digest(DEFAULT_DATASET)) == 16
    assert ready_questions(rows) == rows


def test_every_knowledge_answer_covers_its_keywords():
    rows = [row for row in load_dataset(DEFAULT_DATASET) if row["category"] == "knowledge"]
    misses = [
        (row["id"], coverage(row["reference_answer"], row["keywords"]))
        for row in rows if coverage(row["reference_answer"], row["keywords"]) < 1.0
    ]
    assert misses == []


def test_dataset_rejects_duplicate_id(tmp_path):
    record = {
        "id": "CN-X", "course": "计算机网络", "domain": "传输层", "difficulty": "easy",
        "category": "knowledge", "question": "问", "reference_answer": "答",
        "keywords": ["要点"], "reference_status": "verified", "evidence_section": "", "note": "",
    }
    path = tmp_path / "dup.jsonl"
    path.write_text("\n".join(json.dumps(record, ensure_ascii=False) for _ in range(2)),
                    encoding="utf-8")
    with pytest.raises(DatasetError, match="重复"):
        load_dataset(path)


def test_dataset_rejects_unknown_category(tmp_path):
    path = tmp_path / "cat.jsonl"
    path.write_text(json.dumps({
        "id": "CN-X", "course": "计算机网络", "domain": "传输层", "difficulty": "easy",
        "category": "quiz", "question": "问", "reference_answer": "答", "keywords": ["要点"],
        "reference_status": "verified", "evidence_section": "", "note": "",
    }, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(DatasetError, match="category"):
        load_dataset(path)


def test_refusal_must_live_in_out_of_course_domain(tmp_path):
    path = tmp_path / "ref.jsonl"
    path.write_text(json.dumps({
        "id": "CN-RX", "course": "计算机网络", "domain": "应用层", "difficulty": "easy",
        "category": "refusal", "question": "问", "reference_answer": "答", "keywords": ["要点"],
        "reference_status": "verified", "evidence_section": "", "note": "",
    }, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(DatasetError, match="课程外"):
        load_dataset(path)


def test_pending_question_blocks_evaluation():
    rows = load_dataset(DEFAULT_DATASET)
    rows[0] = {**rows[0], "reference_status": "pending"}
    with pytest.raises(DatasetError, match="未定稿"):
        ready_questions(rows)


def test_distribution_flags_missing_domain():
    rows = [row for row in load_dataset(DEFAULT_DATASET) if row["domain"] != "物理层"]
    stats = distribution(rows)
    assert "物理层" in stats["missing_domains"]
