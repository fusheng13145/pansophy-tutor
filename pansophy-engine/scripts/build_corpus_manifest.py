"""生成课程教材语料清单：来源摘要、分块统计、章节归属与可复现校验。

用法（在 pansophy-engine 目录）：
    .venv\Scripts\python.exe scripts\build_corpus_manifest.py
    .venv\Scripts\python.exe scripts\build_corpus_manifest.py --source <docx> --output <json>

本脚本只读取源文件并调用线上同一套 ``parse_and_chunk``，不写数据库、不写图谱；
输出 JSON 作为 `docs/语料切分清单.md` 的数据底稿，便于核对“源文件 → 章节 → 分块”的可追溯性。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

ENGINE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ENGINE_ROOT.parent
if str(ENGINE_ROOT) not in sys.path:
    sys.path.insert(0, str(ENGINE_ROOT))

from app.ingest.pipeline import parse_and_chunk  # noqa: E402

DEFAULT_SOURCE = REPO_ROOT / "pansophy-backend" / "data" / "uploads" / "计算机网络第八版谢希仁.docx"
DEFAULT_OUTPUT = ENGINE_ROOT / "corpus" / "textbook_manifest.json"
_CHAPTER = re.compile(r"^第\s*([0-9一二三四五六七八九十百]+)\s*章")
_APPENDIX = re.compile(r"^附\s*录\s*([A-Za-z一二三四五六七八九十0-9]+)")


def _chapter_of(section: str | None, current: str) -> str:
    if not section:
        return "前言/未归类"
    chapter = _CHAPTER.match(section)
    if chapter:
        return f"第{chapter.group(1)}章"
    appendix = _APPENDIX.match(section)
    if appendix:
        return f"附录{appendix.group(1)}"
    numbered = re.match(r"^([1-9]\d?)\.", section)
    if numbered:
        return f"第{numbered.group(1)}章"
    return current


def build_manifest(source: Path) -> dict:
    raw = source.read_bytes()
    doc = parse_and_chunk(source.name, source.suffix.lstrip("."), raw)

    sections: "OrderedDict[str, dict]" = OrderedDict()
    current_chapter = "前言/未归类"
    for chunk in doc.chunks:
        title = chunk.section or "未标注"
        chapter = _chapter_of(chunk.section, current_chapter)
        if chapter != current_chapter:
            current_chapter = chapter
        entry = sections.setdefault(
            title,
            {"section": title, "chapter": chapter, "chunks": 0, "chars": 0},
        )
        entry["chunks"] += 1
        entry["chars"] += len(chunk.content)

    chapter_stats: "OrderedDict[str, dict]" = OrderedDict()
    for entry in sections.values():
        stat = chapter_stats.setdefault(
            entry["chapter"], {"chapter": entry["chapter"], "sections": 0, "chunks": 0, "chars": 0}
        )
        stat["sections"] += 1
        stat["chunks"] += entry["chunks"]
        stat["chars"] += entry["chars"]

    return {
        "source": {
            "name": source.name,
            "path": str(source),
            "size_bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest().upper(),
        },
        "parse": {
            "chunk_count": len(doc.chunks),
            "section_count": len(sections),
            "char_count": sum(len(chunk.content) for chunk in doc.chunks),
        },
        "chapters": list(chapter_stats.values()),
        "sections": list(sections.values()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="生成教材语料清单")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    if not args.source.exists():
        print(f"源文件不存在：{args.source}", file=sys.stderr)
        return 2
    manifest = build_manifest(args.source)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"已生成 {args.output}：{manifest['parse']['chunk_count']} 块 / "
        f"{manifest['parse']['section_count']} 节 / {manifest['parse']['char_count']} 字符"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
