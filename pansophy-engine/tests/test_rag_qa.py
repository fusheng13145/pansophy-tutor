"""T3.4 问答生成与溯源测试：编排链路、保守回答、降级与不可用语义（不触达真实模型/库）。"""
import pytest
from fastapi.testclient import TestClient

from app.common.contract import SourceCitation
from app.kg.llm import LlmUnavailableError
from app.kg.schema import EntityType, KnowledgeNode
from app.main import app
from app.rag.graph_context import GraphContext
from app.rag.models import EmbeddingRecord, SearchHit
from app.rag.embedding import EmbeddingUnavailableError
from app.rag.index_store import IndexNotReadyError
from app.rag.qa import QaResult, QaService
from app.rag.routes import get_qa_service


# ── 桩件 ──────────────────────────────────────────────────────────────────

class _FakeRetriever:
    def __init__(self, hits: list[SearchHit]) -> None:
        self._hits = hits
        self.queries: list[str] = []

    def retrieve(self, query, *, k=None, course_id=None, chapter_id=None) -> list[SearchHit]:
        self.queries.append(query)
        return self._hits


class _FakeGraphBuilder:
    def __init__(self, graph: GraphContext) -> None:
        self._graph = graph
        self.calls = 0

    def build(self, query: str, course_ref: str) -> GraphContext:
        self.calls += 1
        return self._graph


class _FakeExpander:
    def __init__(self, text: str | None = "假设性说明", *, fail: bool = False) -> None:
        self._text = text
        self._fail = fail
        self.questions: list[str] = []

    def expand(self, question: str) -> str | None:
        self.questions.append(question)
        if self._fail:
            raise LlmUnavailableError("model down")
        return self._text


class _FakeLlm:
    provider = "fake"
    model = "fake-model"

    def __init__(self, text: str = "基于课程资料的回答", *, fail: bool = False) -> None:
        self._text = text
        self._fail = fail
        self.messages: list[list[dict]] = []

    def chat(self, messages, *, temperature=None, max_tokens=None) -> str:
        self.messages.append(messages)
        if self._fail:
            raise LlmUnavailableError("model down")
        return self._text


def _hit(record_id: str, text: str, meta: dict[str, str]) -> SearchHit:
    return SearchHit(
        record=EmbeddingRecord(id=record_id, text=text, vector=[], meta=meta),
        score=0.9,
    )


def _service(hits: list[SearchHit], graph: GraphContext, llm: _FakeLlm,
             expander: _FakeExpander | None = None) -> QaService:
    return QaService(_FakeRetriever(hits), _FakeGraphBuilder(graph), llm, expander=expander)


# ── 编排服务 ──────────────────────────────────────────────────────────────

def test_answer_uses_llm_and_maps_citations():
    hits = [_hit("c1", "TCP 提供可靠传输", {"doc": "教材.pdf", "section": "5.9"})]
    graph = GraphContext(matched=[], neighbors=[], relations=[])
    llm = _FakeLlm("TCP 通过序号与确认实现可靠传输。")

    result = _service(hits, graph, llm).answer("TCP 如何保证可靠传输？", course_ref="CS101")

    assert result.answer == "TCP 通过序号与确认实现可靠传输。"
    assert result.used_llm is True
    assert result.mode == "FULL"
    assert len(llm.messages) == 1
    assert isinstance(result.citations[0], SourceCitation)
    assert result.citations[0].doc == "教材.pdf"


def test_fallback_answer_when_no_evidence_without_calling_llm():
    graph = GraphContext()
    llm = _FakeLlm("不应被调用的自由发挥")

    result = _service([], graph, llm).answer("课程外的问题", course_ref="CS101")

    assert result.used_llm is False
    assert result.answer == "课程资料中未找到相关依据。"
    assert result.citations == []
    assert llm.messages == []


def test_general_question_without_hits_still_calls_llm():
    """通识问答无检索命中时不能直接拒答，应按通识口径交给模型。"""
    graph = GraphContext()
    llm = _FakeLlm("我是泛知助教，可以回答课程学习与一般常识问题。")

    result = _service([], graph, llm).answer("你是谁")

    assert result.used_llm is True
    assert result.answer == "我是泛知助教，可以回答课程学习与一般常识问题。"
    assert len(llm.messages) == 1
    assert "未限定具体课程" in llm.messages[0][0]["content"]
    assert llm.messages[0][1]["content"].endswith("问题：你是谁")


def test_vector_mode_skips_graph():
    hits = [_hit("c1", "TCP 提供可靠传输", {"doc": "教材.pdf", "section": "5.9"})]
    graph_builder = _FakeGraphBuilder(GraphContext(degraded=True))
    llm = _FakeLlm("仅按文本片段回答。")
    service = QaService(_FakeRetriever(hits), graph_builder, llm)

    result = service.answer("TCP 如何可靠传输？", course_ref="CS101", mode="vector")

    assert graph_builder.calls == 0
    assert result.answer_mode == "vector"
    assert result.graph_degraded is False
    assert result.used_llm is True


def test_graph_mode_skips_vector_retrieval_and_uses_entities():
    graph = GraphContext(matched=[
        KnowledgeNode(type=EntityType.CONCEPT, name="TCP", definition="可靠传输协议")
    ])
    retriever = _FakeRetriever([])
    llm = _FakeLlm("TCP 是面向连接的可靠传输协议。")
    service = QaService(retriever, _FakeGraphBuilder(graph), llm)

    result = service.answer("TCP 是什么？", course_ref="CS101", mode="graph")

    assert retriever.queries == []
    assert result.answer_mode == "graph"
    assert result.used_llm is True
    assert result.hits == []
    assert result.citations


def test_llm_mode_skips_retrieval_and_graph_with_course_scope():
    retriever = _FakeRetriever([_hit("c1", "不应出现", {"doc": "教材.pdf"})])
    graph_builder = _FakeGraphBuilder(GraphContext())
    llm = _FakeLlm("模型常识回答。")
    service = QaService(retriever, graph_builder, llm)

    result = service.answer("什么是 TCP？", course_ref="CS101", mode="llm")

    assert retriever.queries == []
    assert graph_builder.calls == 0
    assert result.answer_mode == "llm"
    assert result.used_llm is True
    assert result.citations == []
    assert "未限定具体课程" in llm.messages[0][0]["content"]


def test_degraded_mode_when_graph_store_unavailable():
    hits = [_hit("c1", "传输层负责端到端通信", {"doc": "教材.pdf", "section": "5.1"})]
    graph = GraphContext(degraded=True)
    llm = _FakeLlm("传输层相关说明。")

    result = _service(hits, graph, llm).answer("传输层是什么", course_ref="CS101")

    assert result.mode == "DEGRADED"
    assert result.graph_degraded is True
    assert result.used_llm is True


def test_hyde_disabled_keeps_original_query():
    hits = [_hit("c1", "TCP 可靠传输", {"doc": "教材.pdf", "section": "5.9"})]
    retriever = _FakeRetriever(hits)
    service = QaService(retriever, _FakeGraphBuilder(GraphContext()), _FakeLlm("回答"))

    result = service.answer("TCP 如何可靠传输？", course_ref="CS101")

    assert retriever.queries == ["TCP 如何可靠传输？"]
    assert result.query_expansion == "off"


def test_hyde_enabled_retrieves_with_original_plus_hypothesis():
    hits = [_hit("c1", "TCP 可靠传输", {"doc": "教材.pdf", "section": "5.9"})]
    retriever = _FakeRetriever(hits)
    expander = _FakeExpander("通过序号、确认与重传保证可靠传输")
    service = QaService(
        retriever, _FakeGraphBuilder(GraphContext()), _FakeLlm("回答"), expander=expander
    )

    result = service.answer("TCP 如何可靠传输？", course_ref="CS101")

    assert len(retriever.queries) == 1
    assert retriever.queries[0].startswith("TCP 如何可靠传输？")
    assert "序号、确认与重传" in retriever.queries[0]
    assert expander.questions == ["TCP 如何可靠传输？"]
    assert result.query_expansion == "hyde"


def test_hyde_failure_falls_back_to_original_query():
    hits = [_hit("c1", "TCP 可靠传输", {"doc": "教材.pdf", "section": "5.9"})]
    retriever = _FakeRetriever(hits)
    service = QaService(
        retriever,
        _FakeGraphBuilder(GraphContext()),
        _FakeLlm("回答"),
        expander=_FakeExpander(fail=True),
    )

    result = service.answer("TCP 如何可靠传输？", course_ref="CS101")

    assert retriever.queries == ["TCP 如何可靠传输？"]
    assert result.query_expansion == "fallback"
    assert result.answer == "回答"


# ── 路由信封 ───────────────────────────────────────────────────────────────

class _StubQa:
    def __init__(self, result: QaResult | None = None, *, fail: bool = False) -> None:
        self._result = result
        self._fail = fail

    def answer(self, question, *, course_ref=None, course_id=None, chapter_id=None,
               history=None, mode="hybrid", temperature=None):
        if self._fail:
            raise LlmUnavailableError("model down")
        return self._result


def _client(stub: _StubQa) -> TestClient:
    app.dependency_overrides[get_qa_service] = lambda: stub
    return TestClient(app)


def test_ask_route_wraps_answer_and_sources():
    result = QaResult(
        answer="可靠传输由确认重传保障。",
        citations=[SourceCitation(doc="教材.pdf", section="5.9")],
        mode="FULL", provider="fake", model="fake-model", used_llm=True,
    )
    client = _client(_StubQa(result))

    resp = client.post("/api/v1/rag/ask", json={"question": "TCP 可靠传输", "course_ref": "CS101"})

    body = resp.json()
    assert body["code"] == 0
    assert body["data"]["answer"] == "可靠传输由确认重传保障。"
    assert body["data"]["provider"] == "fake"
    assert body["data"]["query_expansion"] == "off"
    assert body["sources"][0]["doc"] == "教材.pdf"


def test_ask_route_marks_unavailable_when_llm_down():
    client = _client(_StubQa(fail=True))

    resp = client.post("/api/v1/rag/ask", json={"question": "测试", "course_ref": "CS101"})

    body = resp.json()
    assert body["code"] == 503
    assert body["mode"] == "UNAVAILABLE"
    assert "对话模型不可用" in body["message"]


def test_ask_route_returns_503_when_index_not_ready():
    """索引未加载是服务未就绪，不能返回“课程资料中未找到依据”。"""
    class _IndexDown:
        def answer(self, question, *, course_ref=None, course_id=None, chapter_id=None,
               history=None, mode="hybrid", temperature=None):
            raise IndexNotReadyError("课程检索索引尚未加载")

    client = _client(_IndexDown())

    resp = client.post("/api/v1/rag/ask", json={"question": "测试", "course_ref": "CS101"})

    body = resp.json()
    assert body["code"] == 503
    assert body["mode"] == "UNAVAILABLE"
    assert "索引尚未加载" in body["message"]


def test_ask_route_surfaces_embedding_balance_failure():

    """嵌入 402 不能落进"引擎暂时不可用"兜底，须透出余额原因。"""
    class _EmbeddingDown:
        def answer(self, question, *, course_ref=None, course_id=None, chapter_id=None,
               history=None, mode="hybrid", temperature=None):
            raise EmbeddingUnavailableError("嵌入 API 返回 402：账户余额不足或配额耗尽，请充值或更换兼容服务商")

    client = _client(_EmbeddingDown())

    resp = client.post("/api/v1/rag/ask", json={"question": "测试", "course_ref": "CS101"})

    body = resp.json()
    assert resp.status_code == 503
    assert "嵌入模型不可用" in body["message"]
    assert "402" in body["message"]
    assert body["mode"] == "UNAVAILABLE"


def test_ask_route_rejects_empty_question():
    client = _client(_StubQa())

    resp = client.post("/api/v1/rag/ask", json={"question": "   "})

    body = resp.json()
    assert body["code"] == 400
