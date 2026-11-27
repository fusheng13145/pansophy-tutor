package com.pansophy.tutor.security;

import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;
import com.pansophy.tutor.common.web.ClientInfo;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.script.DefaultRedisScript;
import org.springframework.stereotype.Component;

import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * 登录失败节流守卫（T6.18 / 需求 7.2）：以「来源 IP + 账户」为粒度累计失败次数，达阈值即在窗口内拒绝登录。
 *
 * <p><b>为什么不锁账户</b>：账户级锁定可被任意知道用户名者循环触发（连发 5 次错误密码即可锁住 admin），
 * 构成低成本的账户锁定 DoS。本类只封 (IP, 账户) 组合，受害者换自己的 IP 仍可登录，攻击者锁住的只是自己。</p>
 *
 * <p><b>计数口径</b>：`auth:login:fail:&lt;ip&gt;:&lt;account&gt;`，窗口内 INCR，首个计数才设 TTL；INCR 与 EXPIRE
 * 用 Lua 原子执行，避免"INCR 成功但 EXPIRE 未执行"导致键永不过期、Redis 键空间被伪造流量撑满。
 * Redis 不可用时降级为进程内固定窗口计数——<b>不降级为放行</b>，否则缓存故障即等于关闭防护。</p>
 */
@Component
public class LoginThrottleGuard {

    private static final Logger log = LoggerFactory.getLogger(LoginThrottleGuard.class);

    private static final String KEY_PREFIX = "auth:login:fail:";

    private static final String INCREMENT_LUA =
            "local current = redis.call('INCR', KEYS[1]) "
                    + "if current == 1 then "
                    + "  redis.call('EXPIRE', KEYS[1], ARGV[1]) "
                    + "end "
                    + "return current";

    private static final DefaultRedisScript<Long> INCREMENT_SCRIPT = new DefaultRedisScript<>();

    static {
        INCREMENT_SCRIPT.setScriptText(INCREMENT_LUA);
        INCREMENT_SCRIPT.setResultType(Long.class);
    }

    /** 失败阈值：达到该次数后窗口内直接拒绝（含正确密码），保持锁定语义。 */
    private final int maxFailures;

    /** 计数窗口秒数，同时作为锁定时长：超过即自动解锁，无需额外解锁接口。 */
    private final int windowSeconds;

    private final StringRedisTemplate redisTemplate;

    /** Redis 缺失/异常时的进程内兜底计数。 */
    private final Map<String, Window> memory = new ConcurrentHashMap<>();

    public LoginThrottleGuard(ObjectProvider<StringRedisTemplate> redisTemplateProvider,
                              @Value("${app.login-throttle.max-failures:5}") int maxFailures,
                              @Value("${app.login-throttle.window-seconds:900}") int windowSeconds) {
        this.redisTemplate = redisTemplateProvider.getIfAvailable();
        this.maxFailures = maxFailures;
        this.windowSeconds = windowSeconds;
    }

    /**
     * 登录前置校验：该 (IP, 账户) 已在窗口内达阈值时抛 429，不再校验密码。
     */
    public void assertNotThrottled(ClientInfo client, String account) {
        long failures = currentFailures(key(client, account));
        if (failures >= maxFailures) {
            throw new BusinessException(ErrorCode.TOO_MANY_REQUESTS, throttleMessage());
        }
    }

    /**
     * 记录一次失败。
     *
     * @return {@code true} 表示本次失败已使计数达到阈值，调用方应返回 429
     */
    public boolean recordFailure(ClientInfo client, String account) {
        String key = key(client, account);
        long count = increment(key);
        return count >= maxFailures;
    }

    /** 登录成功后清除该 (IP, 账户) 的失败计数，避免正常用户被历史失败拖累。 */
    public void clearFailures(ClientInfo client, String account) {
        String key = key(client, account);
        memory.remove(key);
        if (redisTemplate == null) {
            return;
        }
        try {
            redisTemplate.delete(key);
        } catch (RuntimeException e) {
            log.warn("登录失败计数清理降级（Redis 异常，内存已清理）：{}", e.getMessage());
        }
    }

    /** 统一的限流提示，含分钟数，便于用户判断等待时长。 */
    public String throttleMessage() {
        long minutes = Math.max(1, windowSeconds / 60);
        return "登录尝试过于频繁，请 " + minutes + " 分钟后再试";
    }

    private long currentFailures(String key) {
        if (redisTemplate != null) {
            try {
                String value = redisTemplate.opsForValue().get(key);
                if (value != null) {
                    return Long.parseLong(value);
                }
                return 0L;
            } catch (NumberFormatException e) {
                log.warn("登录失败计数格式异常，按内存兜底值处理：{}", e.getMessage());
            } catch (RuntimeException e) {
                log.warn("登录节流校验降级（Redis 异常）：{}", e.getMessage());
            }
        }
        return memoryCount(key);
    }

    private long increment(String key) {
        if (redisTemplate != null) {
            try {
                Long count = redisTemplate.execute(INCREMENT_SCRIPT, List.of(key), String.valueOf(windowSeconds));
                if (count != null) {
                    return count;
                }
            } catch (RuntimeException e) {
                log.warn("登录失败计数降级（Redis 异常）：{}", e.getMessage());
            }
        }
        return memoryIncrement(key);
    }

    private long memoryCount(String key) {
        Window window = memory.get(key);
        if (window == null || window.expired(System.currentTimeMillis())) {
            return 0L;
        }
        return window.count;
    }

    private long memoryIncrement(String key) {
        long now = System.currentTimeMillis();
        Window window = memory.compute(key, (k, existing) -> {
            if (existing == null || existing.expired(now)) {
                return new Window(now, 1);
            }
            existing.count++;
            return existing;
        });
        // 惰性清理，避免伪造流量把兜底 map 撑大
        if (memory.size() > 4096) {
            memory.entrySet().removeIf(entry -> entry.getValue().expired(now));
        }
        return window.count;
    }

    private String key(ClientInfo client, String account) {
        String ip = client == null || client.ip() == null || client.ip().isBlank()
                ? "unknown" : client.ip();
        String acct = account == null ? "" : account.trim().toLowerCase(Locale.ROOT);
        return KEY_PREFIX + ip + ":" + acct;
    }

    /** 进程内兜底计数的固定窗口。 */
    private final class Window {
        private final long startedAt;
        private long count;

        Window(long startedAt, long count) {
            this.startedAt = startedAt;
            this.count = count;
        }

        boolean expired(long now) {
            return now - startedAt >= windowSeconds * 1000L;
        }
    }
}
