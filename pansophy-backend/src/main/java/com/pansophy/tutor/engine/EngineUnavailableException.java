package com.pansophy.tutor.engine;

import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;

/**
 * AI 引擎不可用：连接失败、读写超时、引擎返回 5xx 或 UNAVAILABLE 降级状态。
 * 按 7.3 失败显式化要求抛出明确降级语义，不伪装成成功结果。
 */
public class EngineUnavailableException extends BusinessException {

    public EngineUnavailableException(String message) {
        super(ErrorCode.SERVICE_UNAVAILABLE, message);
    }

    public EngineUnavailableException(String message, Throwable cause) {
        super(ErrorCode.SERVICE_UNAVAILABLE, message);
        initCause(cause);
    }
}
