"""测试用嵌入替身：确定性字符哈希向量。

仅供索引 / 检索单测构造可控向量，**不参与生产链路**；生产嵌入只有云端 API 一种实现，
不再提供哈希兜底，避免接口成功而召回失效的静默降级。
"""
from __future__ import annotations

import hashlib
import math


class StubEmbedder:
    """确定性哈希向量：同一文本必得同向量，维度由构造参数固定。"""

    provider = "test-stub"

    def __init__(self, dimensions: int = 16) -> None:
        self._dimensions = dimensions

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def _tokens(self, text: str) -> list[str]:
        text = text.lower().strip()
        if not text:
            return []
        chars = list(text)
        return chars + [text[i : i + 2] for i in range(len(chars) - 1)]

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self._dimensions
        for token in self._tokens(text):
            digest = hashlib.md5(token.encode("utf-8")).hexdigest()
            vector[int(digest[:8], 16) % self._dimensions] += 1.0
        norm = math.sqrt(sum(value * value for value in vector))
        return [value / norm for value in vector] if norm else vector

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)
