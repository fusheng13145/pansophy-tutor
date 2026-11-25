package com.pansophy.tutor.common.exception;

/**
 * 业务异常：携带业务错误码与可读信息，由全局异常处理器统一转换为标准响应信封。
 */
public class BusinessException extends RuntimeException {

    private final int code;

    public BusinessException(int code, String message) {
        super(message);
        this.code = code;
    }

    public BusinessException(String message) {
        this(ErrorCode.BAD_REQUEST, message);
    }

    public int getCode() {
        return code;
    }
}
