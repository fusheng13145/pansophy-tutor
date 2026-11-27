"""云端模型 API 的错误翻译：把上游 HTTP 状态转成可操作的中文原因。

对话与嵌入两条链路共用同一口径，避免同一状态码在两处给出不同措辞；只翻译状态码，
不回显响应体与密钥，符合敏感值不落日志、不回显的约束。
"""


def describe_http_status(status: int, *, credential: str, subject: str) -> str:
    """按状态码给出可定位的原因；``credential`` 为对应的密钥变量名。"""
    if status in (401, 403):
        return f"{subject}鉴权失败（HTTP {status}）：请检查 {credential} 是否有效、是否与服务商匹配"
    if status == 402:
        return f"{subject}返回 402：账户余额不足或配额耗尽，请充值或更换兼容服务商"
    if status == 429:
        return f"{subject}触发限流（HTTP 429）：请稍后重试或调整调用配额"
    if status >= 500:
        return f"{subject}服务端错误（HTTP {status}）：请稍后重试"
    return f"{subject}请求失败（HTTP {status}）"
