package com.pansophy.tutor.admin.dto;

import java.time.LocalDate;

/** AI 调用按日趋势：仅返回有调用的日期。 */
public record AiUsageDaily(
        LocalDate date,
        long calls,
        long successCalls,
        long failedCalls,
        long promptTokens,
        long completionTokens
) {
}
