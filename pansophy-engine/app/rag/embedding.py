"""嵌入向量化抽象（T3.1）：可插拔提供方隔离本地模型 / 远程服务 / 降级兜底。

提供方口径（需求 D-4 可替换）：
- ``OllamaEmbedder``：调用本地 Ollama 兼容嵌入接口；服务不可达时抛
  :class:`EmbeddingUnavailableError`，由上层按降级语义处理，不伪装成功。
- ``HashFallbackEmbedder``：确定性词袋哈希占位向量，仅保证链路可跑通、索引可重建；
  它不是语义嵌入，``degraded`` 标记为 True，接入真实模型后应替换。
"""
from __future__ import annotations

import hashlib
import math
from typing import Protocol, runtime_checkable

import httpx


class EmbeddingUnavailableError(RuntimeError):
    """嵌入提供方不可达或响应不可用；上层据此降级，不把失败包装成成功。"""


@runtime_checkable
class Embedder(Protocol):
    """嵌入提供方统一接口：文本 → 固定维度向量。"""

    provider: str
    degraded: bool

    @property
    def dimensions(self) -> int:
        """向量维度；提供方未确定时返回 0。"""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """批量编码文档文本。"""

    def embed_query(self, text: str) -> list[float]:
        """编码单条查询文本。"""


def _tokenize(text: str) -> list[str]:
    """轻量分词：单字 + 相邻二元组，适配中文；仅用于哈希兜底，不引入外部分词依赖。"""
    text = text.lower().strip()
    if not text:
        return []
    chars = list(text)
    bigrams = [text[i : i + 2] for i in range(len(chars) - 1)]
    return chars + bigrams


class HashFallbackEmbedder:
    """确定性哈希占位嵌入：同文本必得同向量，L2 归一化；非语义相似度。"""

    provider = "hash-fallback"
    degraded = True

    def __init__(self, dimensions: int = 256) -> None:
        self._dimensions = dimensions

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self._dimensions
        for token in _tokenize(text):
            digest = hashlib.md5(token.encode("utf-8")).hexdigest()
            bucket = int(digest[:8], 16) % self._dimensions
            vector[bucket] += 1.0
        norm = math.sqrt(sum(value * value for value in vector))
        if norm > 0:
            vector = [value / norm for value in vector]
        return vector

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


class OllamaEmbedder:
    """本地 Ollama 兼容嵌入提供方（OpenAI 风格 ``/v1/embeddings``）。"""

    provider = "ollama"
    degraded = False

    def __init__(self, base_url: str, model: str, timeout: float = 5.0,
                 dimensions: int | None = None) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout
        self._dimensions = dimensions

    @property
    def dimensions(self) -> int:
        return self._dimensions or 0

    @staticmethod
    def _extract_embeddings(payload: dict) -> list[list[float]]:
        if isinstance(payload.get("embeddings"), list):
            return payload["embeddings"]
        data = payload.get("data")
        if isinstance(data, list):
            return [item.get("embedding", []) for item in data]
        raise ValueError("响应缺少 embeddings / data 字段")

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            response = httpx.post(
                f"{self._base_url}/v1/embeddings",
                json={"model": self._model, "input": texts},
                timeout=self._timeout,
            )
            response.raise_for_status()
            embeddings = self._extract_embeddings(response.json())
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise EmbeddingUnavailableError(f"Ollama 嵌入服务不可用：{exc}") from exc
        if embeddings and self._dimensions is None:
            self._dimensions = len(embeddings[0])
        return embeddings

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]
