package com.pansophy.tutor.common.exception;

/**
 * 业务错误码：与 HTTP 语义对齐，便于前端按 code 区分未登录 / 无权限 / 冲突等场景。
 */
public final class ErrorCode {

    public static final int BAD_REQUEST = 400;
    public static final int UNAUTHORIZED = 401;
    public static final int FORBIDDEN = 403;
    public static final int NOT_FOUND = 404;
    public static final int CONFLICT = 409;
    /** 请求体超过大小上限（上传 20MB / 分片 10MB）。 */
    public static final int PAYLOAD_TOO_LARGE = 413;
    /** 限流 / 登录失败达阈值（需求 7.2）。 */
    public static final int TOO_MANY_REQUESTS = 429;
    public static final int BAD_GATEWAY = 502;
    public static final int SERVICE_UNAVAILABLE = 503;
    public static final int INTERNAL_ERROR = 500;

    private ErrorCode() {
    }
}
