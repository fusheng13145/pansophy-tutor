package com.pansophy.tutor.admin.dto;

/** 审计 KPI：总量、成功 / 失败、成功率与今日 / 近 7 天调用量。 */
public record AuditKpi(
        long total,
        long success,
        long failed,
        double successRate,
        long today,
        long last7Days
) {

    public static AuditKpi of(long total, long success, long today, long last7Days) {
        long failed = total - success;
        double rate = total == 0 ? 0.0 : Math.round(success * 1000.0 / total) / 10.0;
        return new AuditKpi(total, success, failed, rate, today, last7Days);
    }
}
