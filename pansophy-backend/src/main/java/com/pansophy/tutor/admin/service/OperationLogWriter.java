package com.pansophy.tutor.admin.service;

import com.pansophy.tutor.admin.entity.OperationLog;
import com.pansophy.tutor.admin.mapper.OperationLogMapper;
import com.pansophy.tutor.common.web.TrustedClientIpResolver;
import com.pansophy.tutor.security.CurrentUser;
import com.pansophy.tutor.security.SecurityUtils;
import jakarta.servlet.http.HttpServletRequest;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.context.request.RequestContextHolder;
import org.springframework.web.context.request.ServletRequestAttributes;

import java.time.LocalDateTime;

/**
 * 操作审计写入器：把关键维护操作以只追加方式落库（AU-6 / CR 留痕口径）。
 *
 * <p>容错口径：审计写入失败仅记录告警，不回滚或阻断主业务操作；不记录密码、Key 等敏感信息。
 */
@Component
public class OperationLogWriter {

    private static final Logger log = LoggerFactory.getLogger(OperationLogWriter.class);
    private static final int MAX_PARAMS_LENGTH = 1000;

    private final OperationLogMapper operationLogMapper;
    private final TrustedClientIpResolver clientIpResolver;

    public OperationLogWriter(OperationLogMapper operationLogMapper,
                              TrustedClientIpResolver clientIpResolver) {
        this.operationLogMapper = operationLogMapper;
        this.clientIpResolver = clientIpResolver;
    }

    /**
     * 记录一条成功操作。
     *
     * @param module   功能模块（如 KG）
     * @param action   操作类型：CREATE / UPDATE / DELETE / STATE_CHANGE / IMPORT / EXPORT / EXECUTE
     * @param target   操作对象类型（如 NODE / RELATION）
     * @param targetId 操作对象标识（如知识点名称或关系两端）
     * @param method   请求方法与路径简述
     * @param params   变更内容摘要（不含敏感信息，超长截断）
     */
    public void recordSuccess(String module, String action, String target, String targetId,
                              String method, String params) {
        write(module, action, target, targetId, method, params, "SUCCESS", null);
    }

    /** 记录一条失败操作，保留错误摘要。 */
    public void recordFailure(String module, String action, String target, String targetId,
                              String method, String params, String errorMsg) {
        write(module, action, target, targetId, method, params, "FAILED", errorMsg);
    }

    private void write(String module, String action, String target, String targetId,
                       String method, String params, String status, String errorMsg) {
        try {
            CurrentUser user = SecurityUtils.currentUser();
            OperationLog entry = new OperationLog();
            entry.setUserId(user == null ? null : user.userId());
            entry.setUsername(user == null ? null : user.username());
            entry.setModule(module);
            entry.setAction(action);
            entry.setTarget(target);
            entry.setTargetId(targetId);
            entry.setMethod(method);
            entry.setParams(truncate(params));
            entry.setStatus(status);
            entry.setErrorMsg(errorMsg == null ? null : truncate(errorMsg));
            entry.setCreatedAt(LocalDateTime.now());
            fillClientInfo(entry);
            operationLogMapper.insert(entry);
        } catch (RuntimeException e) {
            log.warn("写入操作审计失败（不影响主操作）：{}", e.getMessage());
        }
    }

    private void fillClientInfo(OperationLog entry) {
        try {
            var attributes = RequestContextHolder.getRequestAttributes();
            if (attributes instanceof ServletRequestAttributes servletAttributes) {
                HttpServletRequest request = servletAttributes.getRequest();
                // 与登录节流、限流同源：直连形态下不信任 X-Forwarded-For，避免审计 IP 被客户端伪造
                entry.setIp(clientIpResolver.resolve(request));
                entry.setUserAgent(request.getHeader("User-Agent"));
            }
        } catch (RuntimeException ignored) {
            // 非 Web 上下文（如定时任务）缺失请求信息时留空即可
        }
    }

    private static String truncate(String value) {
        if (value == null) {
            return null;
        }
        return value.length() <= MAX_PARAMS_LENGTH ? value : value.substring(0, MAX_PARAMS_LENGTH);
    }
}
