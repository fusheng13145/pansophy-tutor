"""T2.1 解析 / 清洗 / 分块流水线测试。"""
import pytest

from app.ingest import (
    ParsedDocument,
    UnsupportedDocumentError,
    parse_and_chunk,
)
from app.ingest.cleaner import clean_text
from app.ingest.sectionizer import split_sections
from app.ingest.splitter import split_text


# ── 清洗 ──────────────────────────────────────────────────────────────


def test_clean_strips_invisible_and_control_chars():
    raw = "计算​机​\x00网 络\t\t内容"
    assert clean_text(raw) == "计算机网络 内容"


def test_clean_collapses_cjk_inter_character_spaces():
    """docx/PDF 逐字空格是版式噪声，不应进入 BM25 与重排词面。"""
    assert clean_text("处 在 互 联 网 边 缘") == "处在互联网边缘"
    assert clean_text("TCP 与 IP 地址") == "TCP 与 IP 地址"


def test_clean_collapses_blank_lines():
    assert clean_text("段落一\n\n\n\n段落二") == "段落一\n\n段落二"


def test_clean_merges_cjk_hard_breaks():
    assert clean_text("计算\n机网络") == "计算机网络"


def test_clean_keeps_break_after_sentence_punctuation():
    text = "第一句。\n第二句"
    assert clean_text(text) == text


def test_clean_keeps_line_structure_when_sectionizing():
    text = "1.1 网络体系结构\n计算机网络采用分层结构。"
    assert clean_text(text, merge_linebreaks=False) == text
    assert clean_text(text) == "1.1 网络体系结构计算机网络采用分层结构。"


# ── 分块 ──────────────────────────────────────────────────────────────


def test_split_short_text_single_chunk():
    chunks = split_text("短文本", chunk_size=500, overlap=100)
    assert len(chunks) == 1
    assert chunks[0].content == "短文本"
    assert chunks[0].index == 0


def test_split_empty_text():
    assert split_text("   ") == []


def test_split_long_text_multiple_ordered_chunks():
    text = "网络协议是计算机网络的核心规则。" * 60  # 约 1200 字
    chunks = split_text(text, chunk_size=300, overlap=50)
    assert len(chunks) >= 2
    assert [c.index for c in chunks] == list(range(len(chunks)))
    for chunk in chunks:
        assert chunk.content.strip()
        assert len(chunk.content) <= 320


# ── 章节识别 ───────────────────────────────────────────────────────────


def test_split_sections_recognizes_headings():
    text = "第1章 概述\n网络是计算机系统互联的基础。\n1.1 互联网起源\n互联网始于 ARPANET。"
    sections = split_sections(text)
    assert sections == [
        ("第1章 概述", "网络是计算机系统互联的基础。"),
        ("1.1 互联网起源", "互联网始于 ARPANET。"),
    ]


def test_split_sections_without_heading():
    sections = split_sections("没有标题的一段正文。")
    assert sections == [(None, "没有标题的一段正文。")]


# ── 解析与编排 ────────────────────────────────────────────────────────


def test_parse_txt_roundtrip():
    raw = "第1章 概述\n\n这是一段关于计算机网络的正文内容。".encode("utf-8")
    doc = parse_and_chunk("intro.txt", "txt", raw)
    assert isinstance(doc, ParsedDocument)
    assert doc.file_type == "txt"
    assert doc.chunks
    assert doc.chunks[0].section == "第1章 概述"
    assert [c.index for c in doc.chunks] == list(range(len(doc.chunks)))


def test_parse_unsupported_type_raises():
    with pytest.raises(UnsupportedDocumentError):
        parse_and_chunk("x.exe", "exe", b"MZ")


def test_parse_keeps_numbered_subsection_headings():
    raw = (
        "1.1 网络体系结构\n计算机网络采用分层体系结构。\n"
        "1.2 物理层\n物理层传输原始比特流。"
    ).encode("utf-8")
    doc = parse_and_chunk("sections.txt", "txt", raw)
    assert [chunk.section for chunk in doc.chunks] == [
        "1.1 网络体系结构",
        "1.2 物理层",
    ]


def test_parse_empty_document_yields_no_chunks():
    doc = parse_and_chunk("empty.txt", "txt", b"   ")
    assert doc.chunks == []
