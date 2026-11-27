package com.pansophy.tutor.config;

import com.pansophy.tutor.common.web.TrustedClientIpResolver;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.mock.web.MockFilterChain;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;
import org.springframework.test.util.ReflectionTestUtils;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/**
 * T6.18：登录端点按 IP 固定窗口限流，超限返回 429 信封；伪造 X-Forwarded-For 不得换桶。
 */
class RateLimitFilterTest {

    @SuppressWarnings("unchecked")
    private static RateLimitFilter filter(boolean trustProxyHeader, int loginLimit) {
        ObjectProvider<StringRedisTemplate> provider = mock(ObjectProvider.class);
        when(provider.getIfAvailable()).thenReturn(null);
        RateLimitFilter filter = new RateLimitFilter(provider,
                new TrustedClientIpResolver(trustProxyHeader));
        ReflectionTestUtils.setField(filter, "enabled", true);
        ReflectionTestUtils.setField(filter, "loginLimit", loginLimit);
        ReflectionTestUtils.setField(filter, "loginWindowSeconds", 60);
        ReflectionTestUtils.setField(filter, "registerLimit", 20);
        ReflectionTestUtils.setField(filter, "registerWindowSeconds", 3600);
        return filter;
    }

    private static MockHttpServletRequest loginRequest(String remoteAddr, String forwardedFor) {
        MockHttpServletRequest request = new MockHttpServletRequest("POST", "/api/v1/auth/login");
        request.setRemoteAddr(remoteAddr);
        if (forwardedFor != null) {
            request.addHeader("X-Forwarded-For", forwardedFor);
        }
        return request;
    }

    @Test
    void blocksAfterLimitWith429Envelope() throws Exception {
        RateLimitFilter filter = filter(false, 3);

        for (int i = 0; i < 3; i++) {
            MockHttpServletResponse response = new MockHttpServletResponse();
            filter.doFilter(loginRequest("10.0.0.9", null), response, new MockFilterChain());
            assertEquals(200, response.getStatus(), "第 " + (i + 1) + " 次应放行");
        }

        MockHttpServletResponse blocked = new MockHttpServletResponse();
        filter.doFilter(loginRequest("10.0.0.9", null), blocked, new MockFilterChain());

        assertEquals(429, blocked.getStatus());
        String body = blocked.getContentAsString();
        assertTrue(body.contains("\"code\":429"), body);
        assertTrue(body.contains("请求过于频繁"), body);
    }

    @Test
    void forgedForwardedForDoesNotCreateNewBucket() throws Exception {
        RateLimitFilter filter = filter(false, 1);

        MockHttpServletResponse first = new MockHttpServletResponse();
        filter.doFilter(loginRequest("10.0.0.9", "1.2.3.4"), first, new MockFilterChain());
        assertEquals(200, first.getStatus());

        // 同一 TCP 对端、逐请求换伪造头：仍命中同一桶，被拦下
        MockHttpServletResponse second = new MockHttpServletResponse();
        filter.doFilter(loginRequest("10.0.0.9", "5.6.7.8"), second, new MockFilterChain());
        assertEquals(429, second.getStatus());
    }

    @Test
    void separateIpBucketsAreIndependent() throws Exception {
        RateLimitFilter filter = filter(false, 1);

        MockHttpServletResponse a = new MockHttpServletResponse();
        filter.doFilter(loginRequest("10.0.0.9", null), a, new MockFilterChain());
        MockHttpServletResponse b = new MockHttpServletResponse();
        filter.doFilter(loginRequest("10.0.0.10", null), b, new MockFilterChain());

        assertEquals(200, a.getStatus());
        assertEquals(200, b.getStatus());
    }

    @Test
    void optionsRequestsAreNotCounted() throws Exception {
        RateLimitFilter filter = filter(false, 1);
        MockHttpServletRequest preflight = new MockHttpServletRequest("OPTIONS", "/api/v1/auth/login");
        preflight.setRemoteAddr("10.0.0.9");

        MockHttpServletResponse first = new MockHttpServletResponse();
        filter.doFilter(preflight, first, new MockFilterChain());
        MockHttpServletResponse second = new MockHttpServletResponse();
        filter.doFilter(preflight, second, new MockFilterChain());

        assertEquals(200, first.getStatus());
        assertEquals(200, second.getStatus());
    }

    @Test
    void unrelatedPathsBypassRateLimit() throws Exception {
        RateLimitFilter filter = filter(false, 1);

        MockHttpServletRequest request = new MockHttpServletRequest("GET", "/api/v1/courses");
        request.setRemoteAddr("10.0.0.9");

        MockHttpServletResponse first = new MockHttpServletResponse();
        filter.doFilter(request, first, new MockFilterChain());
        MockHttpServletResponse second = new MockHttpServletResponse();
        filter.doFilter(request, second, new MockFilterChain());

        assertEquals(200, first.getStatus());
        assertEquals(200, second.getStatus());
    }

    @Test
    void disabledSwitchLetsEverythingThrough() throws Exception {
        RateLimitFilter filter = filter(false, 1);
        ReflectionTestUtils.setField(filter, "enabled", false);

        for (int i = 0; i < 3; i++) {
            MockHttpServletResponse response = new MockHttpServletResponse();
            filter.doFilter(loginRequest("10.0.0.9", null), response, new MockFilterChain());
            assertEquals(200, response.getStatus());
        }
    }
}
