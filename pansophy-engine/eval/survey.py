"""T7.4 满意度问卷校验与统计（M-3）。

问卷题项、评分档位与样本口径由 `docs/满意度问卷模板.md` 冻结；本模块只做
“回收表校验 → 有效问卷判定 → 分题 / 分角色汇总 → Markdown 报告”，纯标准库，
不触达用户身份或模型。M-3 = 总体评分 4 分及以上问卷数 ÷ 有效问卷数。
"""
from __future__ import annotations

import csv
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Sequence

from eval.stats import wilson_interval

HEADER = [
    "response_id", "role", "stage", "course",
    "q1", "q2", "q3", "q4", "q5", "q6", "q7",
    "feedback_helpful", "feedback_improve", "feedback_missing", "submitted_at",
]

QUESTIONS = {
    "q1": "答案与课程资料贴合度",
    "q2": "答案溯源可信度",
    "q3": "问答响应速度",
    "q4": "图谱展示清晰度",
    "q5": "学习路径帮助程度",
    "q6": "整体易用性",
    "q7": "总体满意度（M-3）",
}
ROLES = ("教师", "学生")
ROLE_ALIASES = {
    "教师": "教师", "老师": "教师", "teacher": "教师",
    "学生": "学生", "student": "学生",
}
NA_TOKENS = {"", "-", "na", "n/a", "无法评价", "不适用", "none"}
SMALL_SAMPLE_THRESHOLD = 30


def _role(value: str | None, lineno: int) -> str:
    role = str(value or "").strip()
    normalized = ROLE_ALIASES.get(role.lower()) or ROLE_ALIASES.get(role)
    if not normalized:
        raise ValueError(f"第 {lineno} 行 role 必须为 教师/学生，当前: {role or '空'}")
    return normalized


def parse_rating(value: str | None, field: str, lineno: int) -> int | None:
    """评分 1~5；空值 / 无法评价记为 None，其余非法值直接报错而非静默丢弃。"""
    text = str(value or "").strip()
    if text.lower() in NA_TOKENS:
        return None
    try:
        rating = int(text)
    except ValueError as exc:
        raise ValueError(f"第 {lineno} 行 {field} 评分非法: {text}") from exc
    if not 1 <= rating <= 5:
        raise ValueError(f"第 {lineno} 行 {field} 评分越界: {rating}")
    return rating


def load_responses(path: str | Path) -> list[dict]:
    """读取回收 CSV；表头、角色、评分与 response_id 唯一性均校验。"""
    with open(path, encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != HEADER:
            raise ValueError(
                "表头与模板不一致，应为: " + ",".join(HEADER)
                + "；实际: " + ",".join(reader.fieldnames or [])
            )
        rows: list[dict] = []
        seen: set[str] = set()
        for lineno, raw in enumerate(reader, 2):
            response_id = str(raw.get("response_id") or "").strip()
            if not response_id:
                raise ValueError(f"第 {lineno} 行缺少 response_id")
            if response_id in seen:
                raise ValueError(f"第 {lineno} 行 response_id 重复: {response_id}")
            seen.add(response_id)
            row = {
                "response_id": response_id,
                "role": _role(raw.get("role"), lineno),
                "stage": str(raw.get("stage") or "").strip(),
                "course": str(raw.get("course") or "").strip(),
                "submitted_at": str(raw.get("submitted_at") or "").strip(),
            }
            for field in QUESTIONS:
                row[field] = parse_rating(raw.get(field), field, lineno)
            for field in ("feedback_helpful", "feedback_improve", "feedback_missing"):
                row[field] = str(raw.get(field) or "").strip()
            rows.append(row)
    if not rows:
        raise ValueError("回收表为空")
    return rows


def _ratio(success: int, total: int) -> float | None:
    return round(success / total, 4) if total else None


def summarize(rows: Sequence[dict], *, issued: int | None = None) -> dict:
    """按有效问卷（总体评分可判定）汇总 M-3、分题、分角色与开放反馈。"""
    returned = len(rows)
    if issued is not None and issued < returned:
        raise ValueError(f"发放数 {issued} 小于回收数 {returned}")
    valid_rows = [row for row in rows if row["q7"] is not None]
    satisfied = sum(1 for row in valid_rows if row["q7"] >= 4)
    satisfaction = _ratio(satisfied, len(valid_rows))
    low, high = wilson_interval(satisfied, len(valid_rows))

    by_role: dict[str, dict] = {}
    for role in ROLES:
        group = [row for row in rows if row["role"] == role]
        group_valid = [row for row in group if row["q7"] is not None]
        group_satisfied = sum(1 for row in group_valid if row["q7"] >= 4)
        by_role[role] = {
            "returned": len(group),
            "valid": len(group_valid),
            "satisfied": group_satisfied,
            "satisfaction": _ratio(group_satisfied, len(group_valid)),
        }

    questions: dict[str, dict] = {}
    for field, label in QUESTIONS.items():
        values = [row[field] for row in rows if row[field] is not None]
        questions[field] = {
            "label": label,
            "responses": len(values),
            "unrated": returned - len(values),
            "mean": round(sum(values) / len(values), 2) if values else None,
            "satisfied": sum(1 for value in values if value >= 4),
            "satisfaction": _ratio(sum(1 for value in values if value >= 4), len(values)),
        }

    feedback = {
        field: [{"role": row["role"], "text": row[field]} for row in rows if row[field]]
        for field in ("feedback_helpful", "feedback_improve", "feedback_missing")
    }

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "issued": issued,
        "returned": returned,
        "valid": len(valid_rows),
        "invalid": returned - len(valid_rows),
        "response_rate": _ratio(returned, issued) if issued else None,
        "valid_rate": _ratio(len(valid_rows), returned),
        "satisfied": satisfied,
        "satisfaction": satisfaction,
        "satisfaction_ci95": [low, high],
        "small_sample": len(valid_rows) < SMALL_SAMPLE_THRESHOLD,
        "by_role": by_role,
        "questions": questions,
        "feedback": feedback,
        "feedback_counts": {field: len(items) for field, items in feedback.items()},
        "caveat": (
            "M-3 为 4 分及以上问卷数 ÷ 有效问卷数，是待验证目标；有效样本不足 30 份时只作小样本定性结论，"
            "不对外宣称达标。开放反馈按匿名原样归档，引用时去掉可识别个人的信息。"
        ),
    }


def write_template(path: str | Path) -> Path:
    """输出空回收表，列结构冻结，供问卷平台导出后直接映射。"""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8-sig", newline="") as fh:
        csv.writer(fh, lineterminator="\n").writerow(HEADER)
    return out


def write_report(result: dict, path: str | Path) -> Path:
    """Markdown 汇总：总览、分题、分角色与开放反馈。"""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# T7.4 满意度汇总（M-3）",
        "",
        f"> 生成时间：{result['generated_at']} ｜ 发放 {result['issued'] if result['issued'] is not None else '-'} "
        f"｜ 回收 {result['returned']} ｜ 有效 {result['valid']} ｜ 无效 {result['invalid']}",
        "",
        "## 总体",
        "",
        "| 指标 | 值 |",
        "| --- | --- |",
        f"| 回收率 | {result['response_rate']} |",
        f"| 有效率 | {result['valid_rate']} |",
        f"| 满意度（4 分及以上） | {result['satisfaction']} |",
        f"| 95% 置信区间 | {result['satisfaction_ci95']} |",
        f"| 小样本（有效 < 30） | {'是' if result['small_sample'] else '否'} |",
        "",
        "## 分题",
        "",
        "| 题项 | 有效评分 | 未评价 | 平均分 | 4 分及以上占比 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for item in result["questions"].values():
        lines.append(
            f"| {item['label']} | {item['responses']} | {item['unrated']} "
            f"| {item['mean']} | {item['satisfaction']} |"
        )
    lines += ["", "## 分角色", "", "| 角色 | 回收 | 有效 | 满意度 |", "| --- | --- | --- | --- |"]
    for role, item in result["by_role"].items():
        lines.append(f"| {role} | {item['returned']} | {item['valid']} | {item['satisfaction']} |")

    lines += ["", "## 开放反馈", ""]
    titles = {
        "feedback_helpful": "最有帮助的部分",
        "feedback_improve": "最需改进的地方",
        "feedback_missing": "希望补充的内容",
    }
    for field, title in titles.items():
        items = result["feedback"][field]
        lines.append(f"### {title}（{len(items)} 条）")
        lines.append("")
        if not items:
            lines.append("- 暂无")
        for item in items:
            lines.append(f"- [{item['role']}] {item['text']}")
        lines.append("")

    lines += ["## 口径说明", "", f"- {result['caveat']}", ""]
    out.write_text("\n".join(lines), encoding="utf-8")
    return out
