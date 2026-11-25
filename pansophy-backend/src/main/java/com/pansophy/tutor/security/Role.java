package com.pansophy.tutor.security;

import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;

import java.util.Arrays;

/**
 * 固定角色集合（AU-3）：学生 / 教师 / 管理员，首版不做自定义角色。
 */
public enum Role {

    STUDENT, TEACHER, ADMIN;

    public static Role fromString(String value) {
        return Arrays.stream(values())
                .filter(role -> role.name().equalsIgnoreCase(value))
                .findFirst()
                .orElseThrow(() -> new BusinessException(ErrorCode.BAD_REQUEST, "非法角色：" + value));
    }
}
