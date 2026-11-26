package com.pansophy.tutor.engine;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.databind.JsonNode;

import java.util.List;

/**
 * 引擎统一响应信封：与 Python 引擎 EngineResponse 契约对齐。
 *
 * @param code    业务码，0 表示成功
 * @param message 提示信息
 * @param mode    链路状态：FULL 完整 / DEGRADED 降级 / UNAVAILABLE 不可用
 * @param data    业务数据（结构由具体接口定义，先以 JsonNode 保留）
 * @param sources 溯源条目
 */
@JsonIgnoreProperties(ignoreUnknown = true)
public record EngineEnvelope(int code, String message, String mode, JsonNode data,
                              List<SourceCitation> sources) {

    public static final String MODE_FULL = "FULL";
    public static final String MODE_DEGRADED = "DEGRADED";
    public static final String MODE_UNAVAILABLE = "UNAVAILABLE";

    public boolean isUnavailable() {
        return MODE_UNAVAILABLE.equals(mode) || code == 503;
    }

    public boolean isDegraded() {
        return MODE_DEGRADED.equals(mode);
    }
}
