package com.pansophy.tutor.admin.dto;

import com.pansophy.tutor.auth.entity.LoginLog;

import java.time.LocalDateTime;

/** 登录日志视图：成功 / 失败、来源与时间，不含密码或令牌。 */
public record LoginLogView(
        Long id,
        Long userId,
        String username,
        String loginStatus,
        String ipAddress,
        String failureReason,
        LocalDateTime createdAt
) {

    public static LoginLogView from(LoginLog log) {
        return new LoginLogView(
                log.getId(),
                log.getUserId(),
                log.getUsername(),
                log.getLoginStatus(),
                log.getIpAddress(),
                log.getFailureReason(),
                log.getCreatedAt()
        );
    }
}
