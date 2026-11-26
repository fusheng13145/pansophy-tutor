package com.pansophy.tutor.admin.dto;

/** AI 用量汇总：调用次数与 token 合计。 */
public record AiUsageSummary(
        long totalCalls,
        long successCalls,
        long failedCalls,
        long totalPromptTokens,
        long totalCompletionTokens
) {

    public static AiUsageSummary empty() {
        return new AiUsageSummary(0, 0, 0, 0, 0);
    }
}
