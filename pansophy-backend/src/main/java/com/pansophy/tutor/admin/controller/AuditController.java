package com.pansophy.tutor.admin.controller;

import com.pansophy.tutor.admin.dto.AiUsageAggregate;
import com.pansophy.tutor.admin.dto.AiUsagePage;
import com.pansophy.tutor.admin.dto.AuditSummary;
import com.pansophy.tutor.admin.dto.ConfigView;
import com.pansophy.tutor.admin.dto.HealthView;
import com.pansophy.tutor.admin.dto.LoginLogView;
import com.pansophy.tutor.admin.dto.OperationLogView;
import com.pansophy.tutor.admin.service.AuditQueryService;
import com.pansophy.tutor.common.ApiResponse;
import com.pansophy.tutor.common.web.PageResult;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.time.LocalDateTime;
import java.util.List;

/** 管理审计只读接口：日志、用量、配置与健康状态（ADMIN）。 */
@RestController
@RequestMapping("/api/v1/admin/audit")
@PreAuthorize("hasRole('ADMIN')")
public class AuditController {

    private final AuditQueryService auditQueryService;

    public AuditController(AuditQueryService auditQueryService) {
        this.auditQueryService = auditQueryService;
    }

    @GetMapping("/operation-logs")
    public ApiResponse<PageResult<OperationLogView>> operationLogs(
            @RequestParam(required = false) Long userId,
            @RequestParam(required = false) String action,
            @RequestParam(required = false) String status,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) LocalDateTime from,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) LocalDateTime to,
            @RequestParam(defaultValue = "1") int page,
            @RequestParam(defaultValue = "20") int size) {
        return ApiResponse.ok(auditQueryService.operationLogs(userId, action, status, from, to, page, size));
    }

    @GetMapping("/login-logs")
    public ApiResponse<PageResult<LoginLogView>> loginLogs(
            @RequestParam(required = false) String username,
            @RequestParam(required = false) String status,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) LocalDateTime from,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) LocalDateTime to,
            @RequestParam(defaultValue = "1") int page,
            @RequestParam(defaultValue = "20") int size) {
        return ApiResponse.ok(auditQueryService.loginLogs(username, status, from, to, page, size));
    }

    @GetMapping("/ai-usage")
    public ApiResponse<AiUsagePage> aiUsage(
            @RequestParam(required = false) Long userId,
            @RequestParam(required = false) Long courseId,
            @RequestParam(required = false) String scene,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) LocalDateTime from,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) LocalDateTime to,
            @RequestParam(defaultValue = "1") int page,
            @RequestParam(defaultValue = "20") int size) {
        return ApiResponse.ok(auditQueryService.aiUsage(userId, courseId, scene, from, to, page, size));
    }

    @GetMapping("/ai-usage/aggregate")
    public ApiResponse<AiUsageAggregate> aiUsageAggregate(
            @RequestParam(required = false) Long courseId,
            @RequestParam(required = false) String scene,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) LocalDateTime from,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) LocalDateTime to) {
        return ApiResponse.ok(auditQueryService.aiUsageAggregate(courseId, scene, from, to));
    }

    @GetMapping("/summary")
    public ApiResponse<AuditSummary> summary() {
        return ApiResponse.ok(auditQueryService.summary());
    }

    @GetMapping("/configs")
    public ApiResponse<List<ConfigView>> configs() {
        return ApiResponse.ok(auditQueryService.configs());
    }

    @GetMapping("/health")
    public ApiResponse<HealthView> health() {
        return ApiResponse.ok(auditQueryService.health());
    }
}
