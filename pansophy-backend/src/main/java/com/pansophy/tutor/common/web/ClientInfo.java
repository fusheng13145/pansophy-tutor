package com.pansophy.tutor.common.web;

import jakarta.servlet.http.HttpServletRequest;

/**
 * 登录 / 审计所需的客户端上下文：来源 IP、User-Agent 与截断后的设备标识。
 *
 * <p>IP 一律取自 {@link TrustedClientIpResolver}（T6.18 收口）：不再直接读 {@code X-Forwarded-For}
 * 最左段，避免客户端伪造头污染限流键、失败节流键与登录日志。
 */
public record ClientInfo(String ip, String userAgent, String device) {

    public static ClientInfo from(HttpServletRequest request, TrustedClientIpResolver ipResolver) {
        String userAgent = request.getHeader("User-Agent");
        String device = userAgent == null ? null
                : userAgent.length() > 200 ? userAgent.substring(0, 200) : userAgent;
        return new ClientInfo(ipResolver.resolve(request), userAgent, device);
    }
}
