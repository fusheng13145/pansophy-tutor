package com.pansophy.tutor.auth.service;

import com.pansophy.tutor.common.exception.BusinessException;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertThrows;

class PasswordPolicyTest {

    private final PasswordPolicy policy = new PasswordPolicy();

    @Test
    void acceptsLetterDigitPassword() {
        assertDoesNotThrow(() -> policy.validate("abcdef123"));
    }

    @Test
    void rejectsTooShort() {
        assertThrows(BusinessException.class, () -> policy.validate("ab12"));
    }

    @Test
    void rejectsMissingDigit() {
        assertThrows(BusinessException.class, () -> policy.validate("abcdefgh"));
    }

    @Test
    void rejectsMissingLetter() {
        assertThrows(BusinessException.class, () -> policy.validate("12345678"));
    }
}
