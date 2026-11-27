package com.pansophy.tutor.engine;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

import java.util.List;

/**
 * 引擎 /health 响应视图：仅保留健康状态与模型 API 配置校验结果。
 *
 * <p>模型能力统一为云端 API，引擎在缺失密钥 / 端点 / 型号时仍可启动，但问答与入库按不可用
 * 返回；后端健康面板据此把"配置缺失"与"引擎不可达"区分开，避免运维把配置问题误判为宕机。
 */
@JsonIgnoreProperties(ignoreUnknown = true)
public record EngineHealth(String status,
                           @JsonProperty("model_config") ModelConfig modelConfig) {

    public EngineHealth {
        modelConfig = modelConfig == null ? ModelConfig.allConfigured() : modelConfig;
    }

    /** 模型 API 配置校验结果；missing 为缺失的环境变量名，不含取值。 */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record ModelConfig(boolean ok, List<String> missing) {

        public ModelConfig {
            missing = missing == null ? List.of() : List.copyOf(missing);
        }

        static ModelConfig allConfigured() {
            return new ModelConfig(true, List.of());
        }
    }

    /** 配置齐全时返回空列表；缺失则返回缺失变量名。 */
    public List<String> missingModelConfig() {
        return modelConfig.ok() ? List.of() : modelConfig.missing();
    }
}
