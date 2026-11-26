package com.pansophy.tutor.engine;

import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;

/**
 * 引擎契约异常：上游响应格式不符、4xx 拒绝或反序列化失败。
 * 区别于不可达：请求已到达引擎，但返回了后端无法按契约消费的结果。
 */
public class EngineException extends BusinessException {

    public EngineException(String message) {
        super(ErrorCode.BAD_GATEWAY, message);
    }

    public EngineException(String message, Throwable cause) {
        super(ErrorCode.BAD_GATEWAY, message);
        initCause(cause);
    }
}
