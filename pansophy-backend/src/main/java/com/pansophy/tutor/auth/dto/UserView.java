package com.pansophy.tutor.auth.dto;

import com.pansophy.tutor.auth.entity.User;

import java.time.LocalDateTime;

/** 用户视图：不含密码摘要，供登录响应、当前用户与管理列表使用。 */
public record UserView(
        Long id,
        String username,
        String nickname,
        String role,
        String status,
        String avatarUrl,
        LocalDateTime lastLoginAt
) {

    public static UserView from(User user) {
        return new UserView(
                user.getId(),
                user.getUsername(),
                user.getNickname(),
                user.getRole(),
                user.getStatus(),
                user.getAvatarUrl(),
                user.getLastLoginAt()
        );
    }
}
