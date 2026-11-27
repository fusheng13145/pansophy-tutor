package com.pansophy.tutor.admin.dto;

/** 审计概览：操作日志、登录日志、AI 调用三组 KPI。 */
public record AuditSummary(
        AuditKpi operations,
        AuditKpi logins,
        AuditKpi aiCalls
) {
}
