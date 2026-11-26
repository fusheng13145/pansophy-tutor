package com.pansophy.tutor.admin.dto;

import com.pansophy.tutor.admin.entity.AiCallLog;

import java.time.LocalDateTime;

/** AI 调用明细视图。 */
public record AiUsageView(
        Long id,
        Long userId,
        Long courseId,
        String sessionUid,
        String scene,
        String provider,
        String model,
        Integer promptTokens,
        Integer completionTokens,
        Integer durationMs,
        Integer success,
        String errorMsg,
        LocalDateTime createdAt
) {

    public static AiUsageView from(AiCallLog log) {
        return new AiUsageView(
                log.getId(),
                log.getUserId(),
                log.getCourseId(),
                log.getSessionUid(),
                log.getScene(),
                log.getProvider(),
                log.getModel(),
                log.getPromptTokens(),
                log.getCompletionTokens(),
                log.getDurationMs(),
                log.getSuccess(),
                log.getErrorMsg(),
                log.getCreatedAt()
        );
    }
}
