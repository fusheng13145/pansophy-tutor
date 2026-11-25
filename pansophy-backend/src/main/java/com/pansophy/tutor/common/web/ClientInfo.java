package com.pansophy.tutor.common.web;

import jakarta.servlet.http.HttpServletRequest;

/**
 * 登录 / 审计所需的客户端上下文：来源 IP、User-Agent 与截断后的设备标识。
 */
public record ClientInfo(String ip, String userAgent, String device) {

    public static ClientInfo from(HttpServletRequest request) {
        String ip = request.getHeader("X-Forwarded-For");
        if (ip == null || ip.isBlank()) {
            ip = request.getRemoteAddr();
        } else {
            ip = ip.split(",")[0].trim();
        }
        String userAgent = request.getHeader("User-Agent");
        String device = userAgent == null ? null
                : userAgent.length() > 200 ? userAgent.substring(0, 200) : userAgent;
        return new ClientInfo(ip, userAgent, device);
    }
}
