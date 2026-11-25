package com.pansophy.tutor.auth.dto;

/** 登录成功响应：访问令牌 + 用户视图 + 有效期（秒）。 */
public record LoginResponse(
        String token,
        long expiresIn,
        UserView user
) {
}
