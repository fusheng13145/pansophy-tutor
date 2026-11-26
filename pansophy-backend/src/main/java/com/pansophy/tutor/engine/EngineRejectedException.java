package com.pansophy.tutor.engine;

import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;

/**
 * 引擎明确拒绝（4xx）：请求已到达引擎，但因参数校验、对象状态或权限口径被驳回。
 * 按 400 业务错误回传，区别于引擎不可达 / 上游 5xx 的 503 降级。
 */
public class EngineRejectedException extends BusinessException {

    public EngineRejectedException(String message) {
        super(ErrorCode.BAD_REQUEST, message);
    }

    public EngineRejectedException(String message, Throwable cause) {
        super(ErrorCode.BAD_REQUEST, message);
        initCause(cause);
    }
}
