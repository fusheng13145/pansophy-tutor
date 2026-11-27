"""云端 API 端点拼装：统一 `base_url` 两种写法，避免拼接出双 `/v1` 或缺少 `/v1`。

各服务商文档给出的 base URL 并不一致（DeepSeek 为 `https://api.deepseek.com`，硅基流动与
百炼为 `.../v1`），直接拼接极易出现 `.../v1/v1/chat/completions` 或 `.../chat/completions`。
本模块只做确定性的前缀归一，不做隐性回退：非 `/v1` 结尾的地址一律补全到 `/v1`。
"""


def v1_endpoint(base_url: str, path: str) -> str:
    """把 ``base_url`` 归一为含 ``/v1`` 的根地址后拼上 ``path``（path 不带前导斜杠）。"""
    base = (base_url or "").strip().rstrip("/")
    if not base.endswith("/v1"):
        base = f"{base}/v1"
    return f"{base}/{path.lstrip('/')}"
