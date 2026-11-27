"""满意度问卷测试：回收表校验、M-3 换算、分角色统计与报告输出。"""
import csv

import pytest

from eval.survey import HEADER, load_responses, summarize, write_report, write_template


def row(response_id="S-001", role="学生", q7=5, q1=5, q2=4, feedback=""):
    return {
        "response_id": response_id, "role": role, "stage": "首次体验", "course": "计算机网络",
        "q1": q1, "q2": q2, "q3": 4, "q4": 4, "q5": 4, "q6": 4, "q7": q7,
        "feedback_helpful": feedback, "feedback_improve": "", "feedback_missing": "",
        "submitted_at": "2026-11-27T10:00:00",
    }


def write_rows(path, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=HEADER)
        writer.writeheader()
        writer.writerows(rows)


def test_template_has_frozen_header(tmp_path):
    out = write_template(tmp_path / "satisfaction.csv")
    with open(out, encoding="utf-8-sig", newline="") as fh:
        assert next(csv.reader(fh)) == HEADER


def test_load_responses_normalizes_role_alias_and_na(tmp_path):
    rows = [row("S-001", "teacher", q1="无法评价"), row("S-002", "学生", q7="4")]
    path = tmp_path / "responses.csv"
    write_rows(path, rows)

    loaded = load_responses(path)

    assert loaded[0]["role"] == "教师"
    assert loaded[0]["q1"] is None
    assert loaded[1]["q7"] == 4


@pytest.mark.parametrize("bad", ["6", "0", "优秀"])
def test_load_responses_rejects_out_of_range_or_text_rating(tmp_path, bad):
    path = tmp_path / "responses.csv"
    write_rows(path, [row(q1=bad)])

    with pytest.raises(ValueError, match="q1"):
        load_responses(path)


def test_load_responses_rejects_duplicate_id_and_bad_role(tmp_path):
    path = tmp_path / "responses.csv"
    write_rows(path, [row("S-001"), row("S-001")])
    with pytest.raises(ValueError, match="重复"):
        load_responses(path)

    write_rows(path, [row(role="访客")])
    with pytest.raises(ValueError, match="role"):
        load_responses(path)


def test_summarize_m3_uses_valid_questionnaires_only(tmp_path):
    rows = [
        row("S-001", "学生", 5), row("S-002", "学生", 4), row("S-003", "教师", 4),
        row("S-004", "教师", 3), row("S-005", "学生", 2), row("S-006", "教师", "无法评价"),
    ]
    path = tmp_path / "responses.csv"
    write_rows(path, rows)
    result = summarize(load_responses(path), issued=10)

    assert result["returned"] == 6
    assert result["valid"] == 5, "总体评分无法评价不计入有效问卷"
    assert result["satisfied"] == 3
    assert result["satisfaction"] == 0.6
    assert result["response_rate"] == 0.6
    assert result["valid_rate"] == round(5 / 6, 4)
    assert result["small_sample"] is True
    assert result["by_role"]["学生"]["valid"] == 3
    assert result["by_role"]["学生"]["satisfaction"] == round(2 / 3, 4)
    assert result["questions"]["q1"]["responses"] == 6


def test_issued_below_returned_is_rejected(tmp_path):
    path = tmp_path / "responses.csv"
    write_rows(path, [row("S-001"), row("S-002")])

    with pytest.raises(ValueError, match="发放数"):
        summarize(load_responses(path), issued=1)


def test_report_contains_overall_question_and_open_feedback(tmp_path):
    rows = [row("S-001", "学生", 5, feedback="溯源很清楚"), row("S-002", "教师", 3)]
    path = tmp_path / "responses.csv"
    write_rows(path, rows)
    result = summarize(load_responses(path), issued=4)
    report = write_report(result, tmp_path / "report.md")
    text = report.read_text(encoding="utf-8")

    assert "T7.4 满意度汇总" in text
    assert "满意度（4 分及以上）" in text
    assert "总体满意度（M-3）" in text
    assert "溯源很清楚" in text
    assert "小样本" in text
