package com.pansophy.tutor.security;

import io.jsonwebtoken.Claims;
import io.jsonwebtoken.JwtException;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;

class JwtTokenProviderTest {

    private final JwtTokenProvider provider = new JwtTokenProvider(
            "unit-test-secret-key-0123456789abcdefghijklmnopqrstuvwxyz", 3600);

    @Test
    void createAndParseRoundTrip() {
        String jti = provider.generateJti();
        String token = provider.createToken(42L, "alice", jti);

        Claims claims = provider.parse(token);
        assertEquals(42L, provider.getUserId(claims));
        assertEquals("alice", provider.getUsername(claims));
        assertEquals(jti, provider.getJti(claims));
        assertNotNull(claims.getExpiration());
    }

    @Test
    void tokenSignedWithAnotherSecretIsRejected() {
        JwtTokenProvider other = new JwtTokenProvider(
                "another-secret-key-zyxwvutsrqponmlkjihgfedcba9876543210", 3600);
        String token = other.createToken(1L, "bob", other.generateJti());
        assertThrows(JwtException.class, () -> provider.parse(token));
    }
}
