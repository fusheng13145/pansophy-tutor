package com.pansophy.tutor.auth.dto;

/** 管理员编辑用户请求：昵称、角色、状态均可部分更新，未传字段保持不变。 */
public record UpdateUserRequest(
        String nickname,
        String role,
        String status
) {
}
