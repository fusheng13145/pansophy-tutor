package com.pansophy.tutor.auth.dto;

import jakarta.validation.constraints.NotBlank;

/** 管理员重置用户密码请求。 */
public record ResetPasswordRequest(
        @NotBlank(message = "新密码不能为空")
        String newPassword
) {
}
