"""引擎问答客户端（T7.2）：把内部信封协议转成评测所需的扁平稳态结构。

只走引擎内部端点 `POST /api/v1/rag/ask`，不经过后端登录与 CSRF；后端
`/api/v1/chat` 属多轮会话 + SSE 链路，留给 T7.1 HTTP 端到端测试。
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

DEFAULT_BASE = "http://127.0.0.1:8001"
QA_PATH = "/api/v1/rag/ask"


class QaCallError(RuntimeError):
    """引擎问答调用失败（HTTP 异常或信封 code 非 0）。"""

    def __init__(self, message: str, *, code: int | None = None) -> None:
        super().__init__(message)
        self.code = code


class EngineQaClient:
    """单轮问答调用；一个实例复用一个连接配置，逐题串行调用。"""

    def __init__(
        self,
        base_url: str = DEFAULT_BASE,
        *,
        course_id: int | None = None,
        course_ref: str | None = None,
        timeout: float = 120.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.course_id = course_id
        self.course_ref = course_ref
        self.timeout = timeout

    def __call__(self, question: str) -> dict:
        payload: dict = {"question": question}
        if self.course_id is not None:
            payload["course_id"] = self.course_id
        if self.course_ref:
            payload["course_ref"] = self.course_ref
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            self.base_url + QA_PATH,
            data=body,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                envelope = json.loads(response.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:200]
            raise QaCallError(f"HTTP {exc.code}: {detail}", code=exc.code) from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise QaCallError(f"连接失败: {exc}") from exc

        code = envelope.get("code")
        if code != 0:
            raise QaCallError(
                f"引擎返回 code={code}: {envelope.get('message', '')}", code=code
            )
        data = envelope.get("data") or {}
        return {
            "answer": str(data.get("answer") or ""),
            "sources": envelope.get("sources") or [],
            "hits": data.get("hits") or [],
            "mode": data.get("mode") or envelope.get("mode") or "",
            "model": data.get("model") or "",
        }
