"""模型通道降级：默认云端失败后转本机 Ollama，非法请求不降级，双通道失败显式报错。"""
import pytest

from app.kg import llm as llm_module
from app.kg.llm import FallbackLlmClient, LlmUnavailableError, build_llm_client
from app.rag.embedding import (
    EmbeddingUnavailableError,
    FallbackEmbedder,
)


class _StubLlm:
    def __init__(self, provider: str, model: str, *, text: str = "ok", error=None):
        self.provider = provider
        self.model = model
        self._text = text
        self._error = error
        self.calls = 0

    def chat(self, messages, *, temperature=None, max_tokens=None):
        self.calls += 1
        if self._error is not None:
            raise self._error
        return self._text


def test_llm_falls_back_on_402():
    primary = _StubLlm(
        "cloud", "deepseek",
        error=LlmUnavailableError("余额不足", status_code=402),
    )
    fallback = _StubLlm("ollama", "qwen2.5:7b-instruct", text="本地答案")
    client = FallbackLlmClient(primary, fallback)

    assert client.chat([{"role": "user", "content": "hi"}]) == "本地答案"
    assert client.provider == "ollama"
    assert client.model == "qwen2.5:7b-instruct"
    assert fallback.calls == 1


def test_llm_does_not_fallback_on_bad_request():
    primary = _StubLlm(
        "cloud", "deepseek",
        error=LlmUnavailableError("参数非法", status_code=400),
    )
    fallback = _StubLlm("ollama", "qwen2.5:7b-instruct")
    client = FallbackLlmClient(primary, fallback)

    with pytest.raises(LlmUnavailableError):
        client.chat([{"role": "user", "content": "hi"}])
    assert fallback.calls == 0


def test_llm_reports_both_channels_when_both_fail():
    primary = _StubLlm(
        "cloud", "deepseek",
        error=LlmUnavailableError("连接失败", status_code=503),
    )
    fallback = _StubLlm(
        "ollama", "qwen2.5:7b-instruct",
        error=LlmUnavailableError("Ollama 未启动"),
    )
    client = FallbackLlmClient(primary, fallback)

    with pytest.raises(LlmUnavailableError) as exc:
        client.chat([{"role": "user", "content": "hi"}])
    assert "云端" in str(exc.value) and "本地" in str(exc.value)


class _StubEmbedder:
    def __init__(self, provider: str, dimensions: int, *, error=None):
        self.provider = provider
        self._dimensions = dimensions
        self._error = error
        self.calls = 0

    @property
    def dimensions(self):
        return self._dimensions

    def embed_documents(self, texts):
        self.calls += 1
        if self._error is not None:
            raise self._error
        return [[1.0] * self._dimensions for _ in texts]

    def embed_query(self, text):
        return self.embed_documents([text])[0]


def test_embedding_falls_back_and_keeps_dimension():
    primary = _StubEmbedder(
        "cloud", 1024,
        error=EmbeddingUnavailableError("余额不足", status_code=402),
    )
    fallback = _StubEmbedder("ollama", 1024)
    embedder = FallbackEmbedder(primary, fallback)

    vectors = embedder.embed_documents(["一", "二"])
    assert len(vectors) == 2
    assert len(vectors[0]) == 1024
    assert embedder.provider == "ollama"
    assert fallback.calls == 1


def test_embedding_rejects_dimension_mismatch():
    with pytest.raises(EmbeddingUnavailableError):
        FallbackEmbedder(_StubEmbedder("cloud", 768), _StubEmbedder("ollama", 1024))


def test_build_llm_uses_ollama_when_primary_config_missing(monkeypatch):
    monkeypatch.setattr(llm_module.settings, "llm_api_key", "")
    monkeypatch.setattr(llm_module.settings, "model_fallback_enabled", True)

    client = build_llm_client()

    assert client.provider == "ollama"
    assert client.model == llm_module.settings.ollama_llm_model
