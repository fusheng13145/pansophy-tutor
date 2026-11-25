package com.pansophy.tutor.auth.service;

import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;
import org.springframework.stereotype.Component;

/**
 * 密码复杂度策略（AU-4）：长度不少于 8 位，且同时包含字母与数字。
 * 管理员建号、重置密码与后续修改密码共用同一套校验。
 */
@Component
public class PasswordPolicy {

    private static final int MIN_LENGTH = 8;

    public void validate(String rawPassword) {
        if (rawPassword == null || rawPassword.isBlank()) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "密码不能为空");
        }
        if (rawPassword.length() < MIN_LENGTH) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "密码长度不能少于 8 位");
        }
        boolean hasLetter = rawPassword.chars().anyMatch(Character::isLetter);
        boolean hasDigit = rawPassword.chars().anyMatch(Character::isDigit);
        if (!hasLetter || !hasDigit) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "密码须同时包含字母和数字");
        }
    }
}
