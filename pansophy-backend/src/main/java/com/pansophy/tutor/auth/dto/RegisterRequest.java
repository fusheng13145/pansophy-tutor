package com.pansophy.tutor.auth.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/** 自助注册请求：角色由系统强制为 STUDENT，调用方不能指定角色，防止越权提权。 */
public record RegisterRequest(
        @NotBlank(message = "账号不能为空")
        @Size(max = 100, message = "账号长度不能超过 100")
        String username,

        @NotBlank(message = "密码不能为空")
        String password,

        String nickname
) {
}
