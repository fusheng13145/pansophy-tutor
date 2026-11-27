package com.pansophy.tutor.security;

import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;
import com.pansophy.tutor.common.web.ClientInfo;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.ValueOperations;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/**
 * T6.18：登录失败按 (IP, 账户) 计数，达阈值拒绝；换 IP 或换账户不受牵连；成功即清零。
 */
class LoginThrottleGuardTest {

    private static final int MAX_FAILURES = 5;
    private static final int WINDOW_SECONDS = 900;

    @SuppressWarnings("unchecked")
    private static ObjectProvider<StringRedisTemplate> noRedis() {
        ObjectProvider<StringRedisTemplate> provider = mock(ObjectProvider.class);
        when(provider.getIfAvailable()).thenReturn(null);
        return provider;
    }

    private static ClientInfo client(String ip) {
        return new ClientInfo(ip, "junit", "test");
    }

    @Test
    void reachesThresholdOnFifthFailureAndRejectsWith429() {
        LoginThrottleGuard guard = new LoginThrottleGuard(noRedis(), MAX_FAILURES, WINDOW_SECONDS);
        ClientInfo client = client("10.0.0.9");

        for (int i = 1; i < MAX_FAILURES; i++) {
            assertFalse(guard.recordFailure(client, "admin"), "第 " + i + " 次失败不应达阈值");
        }
        assertTrue(guard.recordFailure(client, "admin"));

        BusinessException ex = assertThrows(BusinessException.class,
                () -> guard.assertNotThrottled(client, "admin"));
        assertEquals(ErrorCode.TOO_MANY_REQUESTS, ex.getCode());
        assertTrue(ex.getMessage().contains("15 分钟"), "提示应给出窗口时长：" + ex.getMessage());
    }

    @Test
    void throttleIsScopedToAccountAndIpPair() {
        LoginThrottleGuard guard = new LoginThrottleGuard(noRedis(), MAX_FAILURES, WINDOW_SECONDS);
        ClientInfo attacker = client("198.51.100.20");

        for (int i = 0; i < MAX_FAILURES; i++) {
            guard.recordFailure(attacker, "admin");
        }

        // 同一账户、受害者自己的 IP 不受影响：账户级锁定 DoS 被规避
        guard.assertNotThrottled(client("203.0.113.9"), "admin");
        // 同一攻击 IP、换账户也不受该组合的计数牵连
        guard.assertNotThrottled(attacker, "student1");
    }

    @Test
    void accountNameIsCaseInsensitiveInKey() {
        LoginThrottleGuard guard = new LoginThrottleGuard(noRedis(), MAX_FAILURES, WINDOW_SECONDS);
        ClientInfo client = client("10.0.0.9");

        for (int i = 0; i < MAX_FAILURES; i++) {
            guard.recordFailure(client, "Admin");
        }

        assertThrows(BusinessException.class, () -> guard.assertNotThrottled(client, "admin"));
    }

    @Test
    void successfulLoginClearsFailures() {
        LoginThrottleGuard guard = new LoginThrottleGuard(noRedis(), MAX_FAILURES, WINDOW_SECONDS);
        ClientInfo client = client("10.0.0.9");
        for (int i = 0; i < MAX_FAILURES; i++) {
            guard.recordFailure(client, "admin");
        }

        guard.clearFailures(client, "admin");

        guard.assertNotThrottled(client, "admin");
    }

    @Test
    @SuppressWarnings("unchecked")
    void redisPathUsesAtomicScriptAndIpAccountKey() {
        StringRedisTemplate redisTemplate = mock(StringRedisTemplate.class);
        ObjectProvider<StringRedisTemplate> provider = mock(ObjectProvider.class);
        when(provider.getIfAvailable()).thenReturn(redisTemplate);
        when(redisTemplate.execute(any(), anyList(), any())).thenReturn(MAX_FAILURES - 1L, (long) MAX_FAILURES);

        LoginThrottleGuard guard = new LoginThrottleGuard(provider, MAX_FAILURES, WINDOW_SECONDS);
        ClientInfo client = client("10.0.0.9");

        assertFalse(guard.recordFailure(client, "Admin"));
        assertTrue(guard.recordFailure(client, "Admin"));

        org.mockito.ArgumentCaptor<java.util.List<String>> keys =
                org.mockito.ArgumentCaptor.forClass(java.util.List.class);
        verify(redisTemplate, org.mockito.Mockito.times(2))
                .execute(any(), keys.capture(), any());
        assertEquals("auth:login:fail:10.0.0.9:admin", keys.getValue().get(0));
    }

    @Test
    @SuppressWarnings("unchecked")
    void redisFailureDegradesToMemoryButStillThrottles() {
        StringRedisTemplate redisTemplate = mock(StringRedisTemplate.class);
        ObjectProvider<StringRedisTemplate> provider = mock(ObjectProvider.class);
        when(provider.getIfAvailable()).thenReturn(redisTemplate);
        when(redisTemplate.execute(any(), anyList(), any()))
                .thenThrow(new org.springframework.data.redis.RedisConnectionFailureException("down"));

        LoginThrottleGuard guard = new LoginThrottleGuard(provider, MAX_FAILURES, WINDOW_SECONDS);
        ClientInfo client = client("10.0.0.9");

        for (int i = 1; i <= MAX_FAILURES; i++) {
            boolean reached = guard.recordFailure(client, "admin");
            assertEquals(i >= MAX_FAILURES, reached, "Redis 故障时应由内存兜底继续计数");
        }
        assertThrows(BusinessException.class, () -> guard.assertNotThrottled(client, "admin"));
    }

    @Test
    @SuppressWarnings("unchecked")
    void redisReadFailureFallsBackToMemoryCounter() {
        StringRedisTemplate redisTemplate = mock(StringRedisTemplate.class);
        ObjectProvider<StringRedisTemplate> provider = mock(ObjectProvider.class);
        when(provider.getIfAvailable()).thenReturn(redisTemplate);
        ValueOperations<String, String> valueOps = mock(ValueOperations.class);
        when(redisTemplate.opsForValue()).thenReturn(valueOps);
        when(valueOps.get(any())).thenThrow(new org.springframework.data.redis.RedisConnectionFailureException("down"));

        LoginThrottleGuard guard = new LoginThrottleGuard(provider, MAX_FAILURES, WINDOW_SECONDS);
        ClientInfo client = client("10.0.0.9");
        for (int i = 0; i < MAX_FAILURES - 1; i++) {
            guard.recordFailure(client, "admin");
        }

        guard.assertNotThrottled(client, "admin");
    }
}
