"""按章节把整本教材落成可上传的 TXT，供后端 ``indexOnly`` 分批建索引。

不直接截取分块，而是按 ``split_sections`` 的章节正文落盘，避免分块重叠导致重复正文。
生成文件仍保留“第 N 章 / 附录 X / x.y 小节”标题行，后端再次入库时由同一 sectionizer 识别。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

ENGINE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ENGINE_ROOT.parent
if str(ENGINE_ROOT) not in sys.path:
    sys.path.insert(0, str(ENGINE_ROOT))

from app.ingest.cleaner import clean_text  # noqa: E402
from app.ingest.parser import parse_bytes  # noqa: E402
from app.ingest.sectionizer import split_sections  # noqa: E402

DEFAULT_SOURCE = REPO_ROOT / "pansophy-backend" / "data" / "uploads" / "计算机网络第八版谢希仁.docx"
DEFAULT_OUTPUT_DIR = ENGINE_ROOT / "corpus" / "chapters"
_CHAPTER = re.compile(r"^第\s*([0-9一二三四五六七八九十百]+)\s*章")
_APPENDIX = re.compile(r"^附\s*录\s*([A-Za-z一二三四五六七八九十0-9]+)")


def chapter_of(section: str | None, current: str) -> str:
    if not section:
        return "前言"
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


def safe_file_name(chapter: str) -> str:
    return f"计算机网络_{chapter}.txt"


def split_corpus(source: Path, output_dir: Path) -> dict:
    raw = source.read_bytes()
    text = clean_text(parse_bytes(source.name, source.suffix.lstrip("."), raw), merge_linebreaks=False)
    grouped: "OrderedDict[str, list[tuple[str | None, str]]]" = OrderedDict()
    current = "前言"
    for title, body in split_sections(text):
        chapter = chapter_of(title, current)
        current = chapter
        grouped.setdefault(chapter, []).append((title, body))

    output_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for chapter, sections in grouped.items():
        path = output_dir / safe_file_name(chapter)
        lines = [chapter]
        for title, body in sections:
            if title:
                lines.append(title)
            lines.append(body.strip())
        content = "\n\n".join(lines).strip() + "\n"
        path.write_text(content, encoding="utf-8")
        files.append({
            "chapter": chapter,
            "file": str(path),
            "sections": len(sections),
            "chars": len(content),
        })
    return {"source": str(source), "files": files}


def main() -> int:
    parser = argparse.ArgumentParser(description="按章节落盘教材 TXT")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()
    if not args.source.exists():
        print(f"源文件不存在：{args.source}", file=sys.stderr)
        return 2
    result = split_corpus(args.source, args.output_dir)
    (args.output_dir / "manifest.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    for item in result["files"]:
        print(f"{item['chapter']}\t{item['sections']} 节\t{item['chars']} 字符\t{item['file']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
