package com.pansophy.tutor.auth.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/** 管理员创建用户请求：由管理员分配角色，不开放自助注册。 */
public record CreateUserRequest(
        @NotBlank(message = "账号不能为空")
        @Size(max = 100, message = "账号长度不能超过 100")
        String username,

        @NotBlank(message = "初始密码不能为空")
        String password,

        String nickname,

        @NotBlank(message = "角色不能为空")
        String role,

        String avatarUrl
) {
}
