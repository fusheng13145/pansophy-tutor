"""M7 前置：文档入库编排（解析 → 索引灌入 → 图谱入库）与端点测试。

不触达真实嵌入模型 / Neo4j：嵌入器、双索引与图谱服务均以协议桩件注入；
覆盖归属透传、图谱段降级不阻断文本入库、multipart 信封与 400 口径。
"""
import pytest
from fastapi.testclient import TestClient

from app.ingest.routes import get_ingestion_service
from app.ingest.service import IngestionService
from app.kg.llm import LlmUnavailableError
from app.kg.repository import GraphStoreUnavailableError, WriteSummary
from app.main import app


# ── 桩件 ──────────────────────────────────────────────────────────────────


class _FakeEmbedder:
    provider = "fake"
    degraded = False
    dimensions = 4

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[0.1, 0.2, 0.3, 0.4] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return [0.1, 0.2, 0.3, 0.4]


class _FakeIndex:
    """关键词 / 向量索引共用桩：仅记录灌入条目。"""

    def __init__(self) -> None:
        self.records: list = []

    def upsert(self, record) -> None:
        self.records.append(record)

    def upsert_many(self, records: list) -> None:
        self.records.extend(records)

    def search(self, *args, **kwargs) -> list:
        return []

    def rebuild(self, records: list) -> None:
        self.clear()
        self.upsert_many(records)

    def clear(self) -> None:
        self.records.clear()

    def size(self) -> int:
        return len(self.records)


class _FakeGraphService:
    def __init__(self, summary: WriteSummary | None = None, *, raise_exc: Exception | None = None):
        self._summary = summary or WriteSummary(nodes_upserted=2, relations_upserted=1)
        self._raise_exc = raise_exc
        self.calls: list[dict] = []

    def ingest_document(self, doc, *, course_ref=None, chapter_ref=None):
        self.calls.append({"doc": doc, "course_ref": course_ref, "chapter_ref": chapter_ref})
        if self._raise_exc:
            raise self._raise_exc
        return self._summary


def _service(graph_service: _FakeGraphService | None) -> IngestionService:
    return IngestionService(_FakeEmbedder(), _FakeIndex(), _FakeIndex(), graph_service=graph_service)


def _txt() -> bytes:
    return "第1章 概述\n\nTCP 是传输层协议，通过序号与确认提供可靠传输。".encode("utf-8")


# ── 编排服务 ──────────────────────────────────────────────────────────────


def test_ingest_indexes_chunks_and_passes_refs_to_graph():
    graph = _FakeGraphService()
    service = _service(graph)

    result = service.ingest(
        "intro.txt", "txt", _txt(),
        course_ref="CS101", course_id=1, chapter_id=2, chapter_ref="ch1",
    )

    assert result.chunk_count >= 1
    assert result.indexed == result.chunk_count
    assert result.nodes_upserted == 2
    assert result.relations_upserted == 1
    assert result.graph_degraded is False
    assert result.mode == "FULL"
    assert graph.calls[0]["course_ref"] == "CS101"
    assert graph.calls[0]["chapter_ref"] == "ch1"


def test_graph_store_unavailable_does_not_block_text_index():
    graph = _FakeGraphService(raise_exc=GraphStoreUnavailableError("Neo4j 不可达"))
    service = _service(graph)

    result = service.ingest("intro.txt", "txt", _txt(), course_ref="CS101")

    assert result.indexed >= 1
    assert result.graph_degraded is True
    assert result.mode == "DEGRADED"
    assert result.nodes_upserted == 0
    assert result.relations_upserted == 0


def test_llm_unavailable_marks_graph_degraded():
    graph = _FakeGraphService(raise_exc=LlmUnavailableError("模型不可用"))
    result = _service(graph).ingest("intro.txt", "txt", _txt())

    assert result.graph_degraded is True
    assert result.indexed >= 1


def test_missing_graph_service_marks_degraded():
    result = _service(None).ingest("intro.txt", "txt", _txt())

    assert result.graph_degraded is True
    assert result.indexed >= 1


def test_index_only_rebuilds_text_index_without_touching_graph():
    graph = _FakeGraphService()
    service = _service(graph)

    result = service.ingest("intro.txt", "txt", _txt(), graph_enabled=False)

    assert result.indexed >= 1
    assert result.nodes_upserted == 0
    assert result.relations_upserted == 0
    assert result.graph_degraded is True
    assert graph.calls == []


def test_graph_only_extracts_without_touching_index():
    graph = _FakeGraphService()
    service = _service(graph)

    result = service.ingest("intro.txt", "txt", _txt(), course_ref="CS101", graph_only=True)

    assert result.chunk_count >= 1
    assert result.indexed == 0
    assert result.nodes_upserted == 2
    assert result.relations_upserted == 1
    assert len(graph.calls) == 1


# ── 路由信封 ───────────────────────────────────────────────────────────────


def _client(service: IngestionService) -> TestClient:
    app.dependency_overrides[get_ingestion_service] = lambda: service
    return TestClient(app)


def test_ingest_route_wraps_full_summary():
    client = _client(_service(_FakeGraphService()))

    resp = client.post(
        "/api/v1/ingest",
        files={"file": ("intro.txt", _txt(), "text/plain")},
        data={"course_ref": "CS101", "course_id": "1", "chapter_id": "2"},
    )

    body = resp.json()
    assert body["code"] == 0
    assert body["mode"] == "FULL"
    assert body["data"]["indexed"] >= 1
    assert body["data"]["nodes_upserted"] == 2
    assert body["data"]["graph_degraded"] is False


def test_ingest_route_marks_degraded_when_graph_down():
    graph = _FakeGraphService(raise_exc=GraphStoreUnavailableError("Neo4j 不可达"))
    client = _client(_service(graph))

    resp = client.post(
        "/api/v1/ingest",
        files={"file": ("intro.txt", _txt(), "text/plain")},
        data={"course_ref": "CS101"},
    )

    body = resp.json()
    assert body["code"] == 0
    assert body["mode"] == "DEGRADED"
    assert body["data"]["graph_degraded"] is True


def test_ingest_route_index_only_skips_graph_service():
    graph = _FakeGraphService()
    client = _client(_service(graph))

    resp = client.post(
        "/api/v1/ingest",
        files={"file": ("intro.txt", _txt(), "text/plain")},
        data={"course_ref": "CS101", "index_only": "true"},
    )

    body = resp.json()
    assert body["code"] == 0
    assert body["data"]["indexed"] >= 1
    assert body["data"]["nodes_upserted"] == 0
    assert body["data"]["graph_degraded"] is True
    assert graph.calls == []


def test_ingest_route_rejects_empty_file():
    client = _client(_service(_FakeGraphService()))

    resp = client.post(
        "/api/v1/ingest",
        files={"file": ("empty.txt", b"", "text/plain")},
        data={"course_ref": "CS101"},
    )

    body = resp.json()
    assert body["code"] == 400


def test_ingest_route_rejects_unsupported_type():
    client = _client(_service(_FakeGraphService()))

    resp = client.post(
        "/api/v1/ingest",
        files={"file": ("payload.exe", b"MZ", "application/octet-stream")},
        data={"course_ref": "CS101"},
    )

    body = resp.json()
    assert body["code"] == 400


def test_ingest_route_prefers_explicit_file_type():
    """显式 file_type 透传时优先采用，中文文件名不影响格式判定。"""
    client = _client(_service(_FakeGraphService()))

    resp = client.post(
        "/api/v1/ingest",
        files={"file": ("联调样例.txt", _txt(), "text/plain")},
        data={"course_ref": "CS101", "file_type": "txt"},
    )

    body = resp.json()
    assert body["code"] == 0
    assert body["data"]["indexed"] >= 1


def test_ingest_route_file_type_fallback_when_filename_encoded():
    """filename 被 multipart 编码导致后缀损坏时，file_type 兜底仍可解析。"""
    client = _client(_service(_FakeGraphService()))

    resp = client.post(
        "/api/v1/ingest",
        files={"file": ("=?utf-8?B?Q1MxMDF?=", _txt(), "text/plain")},
        data={"course_ref": "CS101", "file_type": "txt"},
    )

    body = resp.json()
    assert body["code"] == 0
    assert body["data"]["indexed"] >= 1
