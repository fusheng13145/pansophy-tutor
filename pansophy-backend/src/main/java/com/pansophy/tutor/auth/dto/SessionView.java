package com.pansophy.tutor.auth.dto;

import com.pansophy.tutor.auth.entity.UserSession;

import java.time.LocalDateTime;

/** 会话视图：管理员查看与强制下线使用，不暴露令牌摘要。 */
public record SessionView(
        Long id,
        Long userId,
        String username,
        String device,
        String ipAddress,
        String userAgent,
        String status,
        LocalDateTime expiresAt,
        LocalDateTime lastActivityAt,
        LocalDateTime createdAt
) {

    public static SessionView from(UserSession session, String username) {
        return new SessionView(
                session.getId(),
                session.getUserId(),
                username,
                session.getDevice(),
                session.getIpAddress(),
                session.getUserAgent(),
                session.getStatus(),
                session.getExpiresAt(),
                session.getLastActivityAt(),
                session.getCreatedAt()
        );
    }
}
