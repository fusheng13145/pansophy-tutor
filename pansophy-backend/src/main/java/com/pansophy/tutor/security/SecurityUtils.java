package com.pansophy.tutor.security;

import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;

/** 安全上下文读取工具：业务代码从这里取当前登录用户。 */
public final class SecurityUtils {

    private SecurityUtils() {
    }

    public static CurrentUser currentUser() {
        Authentication authentication = SecurityContextHolder.getContext().getAuthentication();
        if (authentication != null && authentication.getPrincipal() instanceof CurrentUser currentUser) {
            return currentUser;
        }
        return null;
    }

    public static Long currentUserId() {
        CurrentUser user = currentUser();
        return user == null ? null : user.userId();
    }
}
