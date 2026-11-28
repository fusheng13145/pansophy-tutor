"""一次性回填：把 KnowledgeNode.chapter 从 prov_section / 来源文档补齐。

背景：关系端点占位节点没有 chapter，旧数据里有 1,105 个节点章节为空，
层次树因此把大量知识点堆到“未归类”。本脚本只补空值，不覆盖已有章节，
可重复执行。

用法（在 pansophy-engine 目录）：
    .venv/Scripts/python.exe scripts/backfill_chapter.py --dry-run
    .venv/Scripts/python.exe scripts/backfill_chapter.py
"""

from __future__ import annotations

import argparse
import datetime
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from neo4j import GraphDatabase  # noqa: E402

CHAPTER_BY_DOC = {
    "计算机网络_前言.txt": "前言",
    "计算机网络_第1章.txt": "第1章 概述",
    "计算机网络_第2章.txt": "第2章 物理层",
    "计算机网络_第3章.txt": "第3章 数据链路层",
    "计算机网络_第4章.txt": "第4章 网络层",
    "计算机网络_第5章.txt": "第5章 传输层",
    "计算机网络_第6章.txt": "第6章 应用层",
    "计算机网络_第7章.txt": "第7章 网络安全",
    "计算机网络_第8章.txt": "第8章 互联网上的音频/视频服务",
    "计算机网络_第9章.txt": "第9章 无线网络和移动网络",
    "计算机网络_附录A.txt": "附录A 部分习题的解答",
    "计算机网络_附录B.txt": "附录B 英文缩写词",
    "计算机网络_附录C.txt": "附录C 参考文献与网址",
}


def clean_section(value: str | None) -> str | None:
    if not value:
        return None
    text = re.sub(r"\s+", " ", value).strip()
    match = re.match(r"^第\s*(\d+)\s*章\s*(.*)$", text)
    if match:
        title = match.group(2).strip()
        return f"第{match.group(1)}章{(' ' + title) if title else ''}"
    match = re.match(r"^附\s*录\s*([ABC])\s*(.*)$", text, re.IGNORECASE)
    if match:
        title = match.group(2).strip()
        return f"附录{match.group(1).upper()}{(' ' + title) if title else ''}"
    return text


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--course", default="CS101")
    parser.add_argument("--uri", default="bolt://127.0.0.1:7687")
    parser.add_argument("--user", default="neo4j")
    parser.add_argument("--password", default="")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    driver = GraphDatabase.driver(args.uri, auth=(args.user, args.password))
    with driver.session() as session:
        before = session.run(
            """
            MATCH (n:KnowledgeNode {course_ref: $course})
            RETURN count(n) AS total,
                   count(CASE WHEN n.chapter IS NULL OR trim(n.chapter) = '' THEN 1 END) AS missing
            """,
            course=args.course,
        ).single()
        print(f"before: total={before['total']} missing={before['missing']}")

        rows = list(
            session.run(
                """
                MATCH (n:KnowledgeNode {course_ref: $course})
                WHERE n.chapter IS NULL OR trim(n.chapter) = ''
                RETURN elementId(n) AS eid, n.prov_section AS section, n.prov_doc AS doc
                """,
                course=args.course,
            )
        )
        updates = []
        fallback = 0
        for row in rows:
            section = clean_section(row["section"])
            if section:
                updates.append((row["eid"], section))
                continue
            chapter = CHAPTER_BY_DOC.get(row["doc"] or "")
            if chapter:
                updates.append((row["eid"], chapter))
                fallback += 1
            else:
                print(f"unresolved: {row['eid']} doc={row['doc']!r} section={row['section']!r}")

        print(f"planned={len(updates)} from_section={len(updates) - fallback} from_doc={fallback}")
        if args.dry_run or not updates:
            driver.close()
            return

        session.run(
            """
            UNWIND $updates AS item
            MATCH (n:KnowledgeNode {course_ref: $course})
            WHERE elementId(n) = item.eid
              AND (n.chapter IS NULL OR trim(n.chapter) = '')
            SET n.chapter = item.chapter, n.updated_at = $now
            """,
            course=args.course,
            updates=[{"eid": eid, "chapter": chapter} for eid, chapter in updates],
            now=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        )
        after = session.run(
            """
            MATCH (n:KnowledgeNode {course_ref: $course})
            RETURN count(CASE WHEN n.chapter IS NULL OR trim(n.chapter) = '' THEN 1 END) AS missing
            """,
            course=args.course,
        ).single()
        print(f"after: missing={after['missing']}")

    driver.close()


if __name__ == "__main__":
    main()
