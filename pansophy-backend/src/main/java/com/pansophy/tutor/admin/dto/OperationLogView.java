package com.pansophy.tutor.admin.dto;

import com.pansophy.tutor.admin.entity.OperationLog;

import java.time.LocalDateTime;

/** 操作日志视图。 */
public record OperationLogView(
        Long id,
        Long userId,
        String username,
        String module,
        String action,
        String target,
        String targetId,
        String ip,
        String method,
        Long durationMs,
        String status,
        String errorMsg,
        LocalDateTime createdAt
) {

    public static OperationLogView from(OperationLog log) {
        return new OperationLogView(
                log.getId(),
                log.getUserId(),
                log.getUsername(),
                log.getModule(),
                log.getAction(),
                log.getTarget(),
                log.getTargetId(),
                log.getIp(),
                log.getMethod(),
                log.getDurationMs(),
                log.getStatus(),
                log.getErrorMsg(),
                log.getCreatedAt()
        );
    }
}
