"""一次性迁移：按 raw_label 把 CS101 关系边重归一到八类词表。

用法（在 pansophy-engine 目录）：
    .venv/Scripts/python.exe scripts/migrate_relation_labels.py --dry-run
    .venv/Scripts/python.exe scripts/migrate_relation_labels.py

只修改 :RELATES 边的 type 属性，不删除、不新增边；可重复执行。
"""

from __future__ import annotations

import argparse
import collections
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from neo4j import GraphDatabase  # noqa: E402

from app.kg.schema import normalize_relation  # noqa: E402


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
            MATCH ()-[r:RELATES {course_ref: $course}]->()
            RETURN r.type AS type, count(*) AS total
            ORDER BY total DESC
            """,
            course=args.course,
        )
        print("before")
        for record in before:
            print(f"  {record['type']}: {record['total']}")

        edges = list(
            session.run(
                """
                MATCH ()-[r:RELATES {course_ref: $course}]->()
                RETURN elementId(r) AS eid, r.raw_label AS raw_label, r.type AS old_type
                """,
                course=args.course,
            )
        )
        changes = []
        for edge in edges:
            new_type = normalize_relation(edge["raw_label"]).value
            if new_type != edge["old_type"]:
                changes.append({"eid": edge["eid"], "type": new_type})
        print(f"edges={len(edges)} changes={len(changes)}")

        if args.dry_run:
            print("dry-run：未写入")
        elif changes:
            session.run(
                """
                UNWIND $rows AS row
                MATCH ()-[r:RELATES]->()
                WHERE elementId(r) = row.eid
                SET r.type = row.type
                """,
                rows=changes,
            ).consume()
            print(f"updated={len(changes)}")
        else:
            print("no changes")

        after = session.run(
            """
            MATCH ()-[r:RELATES {course_ref: $course}]->()
            RETURN r.type AS type, count(*) AS total
            ORDER BY total DESC
            """,
            course=args.course,
        )
        print("after")
        for record in after:
            print(f"  {record['type']}: {record['total']}")

        labels = collections.Counter(
            record["raw_label"]
            for record in session.run(
                """
                MATCH ()-[r:RELATES {course_ref: $course}]->()
                WHERE r.raw_label IN ['包含', '包括', '是', '属于', '用于']
                RETURN r.raw_label AS raw_label
                """,
                course=args.course,
            )
        )
        print("required raw labels", dict(labels))
    driver.close()


if __name__ == "__main__":
    main()
