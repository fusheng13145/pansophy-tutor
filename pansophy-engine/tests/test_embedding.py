"""T3.1 嵌入提供方测试：云端配置校验、响应解析、维度一致性与上游错误翻译。"""
import httpx
import pytest

from app.rag import embedding as embedding_module
from app.rag.embedding import EmbeddingUnavailableError, OpenAiCompatibleEmbedder


def _response(status: int, payload: dict | None = None) -> httpx.Response:
    return httpx.Response(
        status,
        json=payload,
        request=httpx.Request("POST", "https://api.example.com/v1/embeddings"),
    )


def _patch_post(monkeypatch, handler):
    """把 httpx.post 替换为 handler，返回其被调用次数列表。"""
    calls: list[dict] = []

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append({"url": url, "json": json, "headers": headers})
        return handler(json)

    monkeypatch.setattr(embedding_module.httpx, "post", fake_post)
    return calls


def test_missing_config_raises_with_variable_names():
    with pytest.raises(EmbeddingUnavailableError) as exc:
        OpenAiCompatibleEmbedder("", "", api_key="")

    message = str(exc.value)
    assert "EMBEDDING_BASE_URL" in message
    assert "EMBEDDING_API_KEY" in message
    assert "EMBEDDING_MODEL" in message


def test_embed_documents_parses_openai_payload_and_learns_dimensions(monkeypatch):
    def handler(_payload):
        return _response(200, {"data": [{"embedding": [0.1, 0.2, 0.3]}, {"embedding": [0.4, 0.5, 0.6]}]})

    calls = _patch_post(monkeypatch, handler)
    embedder = OpenAiCompatibleEmbedder(
        "https://api.example.com/v1", "test-embed", api_key="sk-test", dimensions=0, batch_size=2
    )

    vectors = embedder.embed_documents(["第一段", "第二段"])

    assert len(vectors) == 2
    assert len(vectors[0]) == 3
    assert embedder.dimensions == 3
    assert calls[0]["url"] == "https://api.example.com/v1/embeddings"
    assert calls[0]["headers"]["Authorization"] == "Bearer sk-test"
    assert calls[0]["json"]["model"] == "test-embed"


def test_batches_split_requests(monkeypatch):
    def handler(_payload):
        return _response(200, {"data": [{"embedding": [1.0, 0.0]} for _ in _payload["input"]]})

    calls = _patch_post(monkeypatch, handler)
    embedder = OpenAiCompatibleEmbedder(
        "https://api.example.com/v1", "test-embed", api_key="sk-test", dimensions=2, batch_size=2
    )

    vectors = embedder.embed_documents(["一", "二", "三", "四", "五"])

    assert len(vectors) == 5
    assert [len(call["json"]["input"]) for call in calls] == [2, 2, 1]


def test_dimension_mismatch_raises_before_indexing(monkeypatch):
    def handler(_payload):
        return _response(200, {"data": [{"embedding": [0.0, 1.0]}]})

    _patch_post(monkeypatch, handler)
    embedder = OpenAiCompatibleEmbedder(
        "https://api.example.com/v1", "test-embed", api_key="sk-test", dimensions=1024
    )

    with pytest.raises(EmbeddingUnavailableError) as exc:
        embedder.embed_query("维度不一致")
    assert "EMBEDDING_DIMENSIONS=1024" in str(exc.value)


def test_upstream_401_reports_credential(monkeypatch):
    def handler(_payload):
        return _response(401, {"message": "invalid api key"})

    _patch_post(monkeypatch, handler)
    embedder = OpenAiCompatibleEmbedder(
        "https://api.example.com/v1", "test-embed", api_key="bad-key", dimensions=0
    )

    with pytest.raises(EmbeddingUnavailableError) as exc:
        embedder.embed_query("鉴权失败")
    assert "EMBEDDING_API_KEY" in str(exc.value)
    assert "401" in str(exc.value)


def test_blank_data_is_unavailable(monkeypatch):
    def handler(_payload):
        return _response(200, {"data": []})

    _patch_post(monkeypatch, handler)
    embedder = OpenAiCompatibleEmbedder(
        "https://api.example.com/v1", "test-embed", api_key="sk-test", dimensions=0
    )

    with pytest.raises(EmbeddingUnavailableError, match="data"):
        embedder.embed_query("空响应")


def test_base_url_without_v1_is_normalized(monkeypatch):
    def handler(_payload):
        return _response(200, {"data": [{"embedding": [0.2, 0.4]}]})

    calls = _patch_post(monkeypatch, handler)
    embedder = OpenAiCompatibleEmbedder(
        "https://api.example.com", "test-embed", api_key="sk-test", dimensions=2
    )

    embedder.embed_query("归一化 base_url")

    assert calls[0]["url"] == "https://api.example.com/v1/embeddings"


def test_unreachable_endpoint_raises():
    embedder = OpenAiCompatibleEmbedder(
        "http://127.0.0.1:1", "test-embed", api_key="sk-test", timeout=0.2
    )
    with pytest.raises(EmbeddingUnavailableError):
        embedder.embed_query("连接应被拒绝")
