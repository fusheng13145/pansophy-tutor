"""按章触发图谱抽取，不重建文本索引（graph_only）。

用于整本教材文本索引完成后单独重抽候选图谱；不经过后端文档表，避免重复上传。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import httpx

DEFAULT_DIR = Path(__file__).resolve().parents[1] / "corpus" / "chapters"


def main() -> int:
    parser = argparse.ArgumentParser(description="按章抽取图谱（仅图谱）")
    parser.add_argument("--base-url", default="http://127.0.0.1:8001")
    parser.add_argument("--course-ref", default="CS101")
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    parser.add_argument("--timeout", type=float, default=7200.0)
    parser.add_argument("--only", default="", help="只处理文件名包含该值的章节")
    parser.add_argument("--skip", nargs="*", default=[], help="跳过文件名包含这些值的章节")
    args = parser.parse_args()

    files = sorted(args.dir.glob("计算机网络_*.txt"))
    if args.only:
        files = [path for path in files if args.only in path.name]
    if args.skip:
        files = [path for path in files if not any(s in path.name for s in args.skip)]
    if not files:
        print(f"未找到章节 TXT：{args.dir}", file=sys.stderr)
        return 2

    with httpx.Client(timeout=args.timeout) as client:
        for path in files:
            print(f"START\t{path.name}", flush=True)
            with path.open("rb") as handle:
                response = client.post(
                    f"{args.base_url}/api/v1/ingest",
                    data={"course_ref": args.course_ref, "graph_only": "true"},
                    files={"file": (path.name, handle, "text/plain")},
                )
            response.raise_for_status()
            payload = response.json()
            data = payload.get("data") or {}
            print(
                f"DONE\t{path.name}\tchunks={data.get('chunk_count')}"
                f"\tindex={data.get('indexed')}\tnodes={data.get('nodes_upserted')}"
                f"\trels={data.get('relations_upserted')}\tmode={payload.get('mode')}",
                flush=True,
            )
            if data.get("graph_degraded"):
                print("DEGRADED\t图谱段未完成，停止后续章节", flush=True)
                return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
