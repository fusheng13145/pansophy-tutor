package com.pansophy.tutor.common.web;

import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;

import static org.junit.jupiter.api.Assertions.assertEquals;

/**
 * T6.18 负例：直连形态下伪造转发头不得改变安全决策用的客户端 IP。
 */
class TrustedClientIpResolverTest {

    private static MockHttpServletRequest request(String remoteAddr, String xff, String realIp) {
        MockHttpServletRequest request = new MockHttpServletRequest("POST", "/api/v1/auth/login");
        request.setRemoteAddr(remoteAddr);
        if (xff != null) {
            request.addHeader("X-Forwarded-For", xff);
        }
        if (realIp != null) {
            request.addHeader("X-Real-IP", realIp);
        }
        return request;
    }

    @Test
    void untrustedModeIgnoresForgedForwardedHeaders() {
        TrustedClientIpResolver resolver = new TrustedClientIpResolver(false);

        assertEquals("10.0.0.9",
                resolver.resolve(request("10.0.0.9", "1.2.3.4, 5.6.7.8", "1.2.3.4")));
    }

    @Test
    void trustedModeUsesProxyOverwrittenRealIp() {
        TrustedClientIpResolver resolver = new TrustedClientIpResolver(true);

        assertEquals("203.0.113.7",
                resolver.resolve(request("10.0.0.9", "1.2.3.4", "203.0.113.7")));
    }

    @Test
    void trustedModeStillIgnoresForwardedForWhenRealIpMissing() {
        TrustedClientIpResolver resolver = new TrustedClientIpResolver(true);

        assertEquals("10.0.0.9", resolver.resolve(request("10.0.0.9", "1.2.3.4", null)));
    }

    @Test
    void trustedModeFallsBackForUnusableRealIp() {
        TrustedClientIpResolver resolver = new TrustedClientIpResolver(true);

        assertEquals("10.0.0.9", resolver.resolve(request("10.0.0.9", null, "unknown")));
        assertEquals("10.0.0.9", resolver.resolve(request("10.0.0.9", null, "   ")));
        assertEquals("10.0.0.9", resolver.resolve(request("10.0.0.9", null, "x".repeat(60))));
    }
}
