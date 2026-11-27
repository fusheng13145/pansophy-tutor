package com.pansophy.tutor.admin.dto;

/** AI 用量聚合行：按课程或场景汇总，空分组不返回。 */
public record AiUsageBucket(
        String key,
        String label,
        long calls,
        long successCalls,
        long failedCalls,
        long promptTokens,
        long completionTokens
) {
}
