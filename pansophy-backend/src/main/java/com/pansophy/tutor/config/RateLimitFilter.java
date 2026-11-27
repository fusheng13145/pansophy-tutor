package com.pansophy.tutor.config;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.pansophy.tutor.common.ApiResponse;
import com.pansophy.tutor.common.exception.ErrorCode;
import com.pansophy.tutor.common.web.TrustedClientIpResolver;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.script.DefaultRedisScript;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * 敏感端点限流过滤器（T6.18 / 需求 7.2）：按客户端 IP 做固定窗口计数，超限统一返回 429 信封。
 *
 * <p><b>覆盖范围</b>：本轮只挂登录与注册两个未认证端点（排期 T6.18）；AI 调用与上传的频率约束归 T6.19，
 * 届时只需在 {@link #resolveRule} 增一条规则，不必另起过滤器。</p>
 *
 * <p><b>计数落点</b>：优先 Redis（INCR + EXPIRE 的 Lua 原子执行，多实例共享同一窗口，攻击者无法轮询节点绕过）；
 * Redis 缺失或异常时降级为本进程固定窗口，保证缓存故障不导致全站不可用，也不会退化为完全不限流。</p>
 *
 * <p><b>IP 口径</b>：一律走 {@link TrustedClientIpResolver}，与登录失败节流、审计同源；
 * 直连形态下不信任任何转发头，伪造 {@code X-Forwarded-For} 无法换桶。</p>
 */
@Component
@Order(Ordered.HIGHEST_PRECEDENCE)
public class RateLimitFilter extends OncePerRequestFilter {

    private static final Logger log = LoggerFactory.getLogger(RateLimitFilter.class);

    private static final ObjectMapper OBJECT_MAPPER = new ObjectMapper();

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

    private final TrustedClientIpResolver clientIpResolver;

    /** Redis 限流器；缺失时（如未启用 Redis 的测试上下文）自动走本地桶。 */
    private final StringRedisTemplate redisTemplate;

    /** 本地兜底桶。 */
    private final Map<String, Bucket> buckets = new ConcurrentHashMap<>();

    @Value("${app.ratelimit.enabled:true}")
    private boolean enabled;

    @Value("${app.ratelimit.login.limit:10}")
    private int loginLimit;

    @Value("${app.ratelimit.login.window-seconds:60}")
    private int loginWindowSeconds;

    @Value("${app.ratelimit.register.limit:20}")
    private int registerLimit;

    @Value("${app.ratelimit.register.window-seconds:3600}")
    private int registerWindowSeconds;

    public RateLimitFilter(ObjectProvider<StringRedisTemplate> redisTemplateProvider,
                           TrustedClientIpResolver clientIpResolver) {
        this.redisTemplate = redisTemplateProvider.getIfAvailable();
        this.clientIpResolver = clientIpResolver;
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response,
                                    FilterChain chain) throws ServletException, IOException {
        if (!enabled || "OPTIONS".equalsIgnoreCase(request.getMethod())) {
            chain.doFilter(request, response);
            return;
        }

        Rule rule = resolveRule(request.getRequestURI(), clientIpResolver.resolve(request));
        if (rule != null && !tryAcquire(rule)) {
            response.setStatus(ErrorCode.TOO_MANY_REQUESTS);
            response.setContentType("application/json;charset=UTF-8");
            OBJECT_MAPPER.writeValue(response.getWriter(),
                    ApiResponse.fail(ErrorCode.TOO_MANY_REQUESTS, "请求过于频繁，请稍后再试"));
            return;
        }
        chain.doFilter(request, response);
    }

    /** 按路径匹配限流规则；新增端点（AI / 上传，T6.19）在此追加即可。 */
    private Rule resolveRule(String path, String clientIp) {
        if (path.startsWith("/api/v1/auth/login")) {
            return new Rule("login", clientIp, loginLimit, loginWindowSeconds);
        }
        if (path.startsWith("/api/v1/auth/register")) {
            // 注册是低频动作，按小时计更贴合真实使用，也避免误伤共享出口 IP
            return new Rule("register", clientIp, registerLimit, registerWindowSeconds);
        }
        return null;
    }

    private boolean tryAcquire(Rule rule) {
        if (redisTemplate != null) {
            try {
                return tryAcquireRedis(rule);
            } catch (RuntimeException e) {
                log.warn("Redis 限流执行异常，降级本地计数（bucket={}）：{}", rule.bucketKey(), e.getMessage());
            }
        }
        return tryAcquireLocal(rule);
    }

    private boolean tryAcquireRedis(Rule rule) {
        long nowSec = System.currentTimeMillis() / 1000;
        long windowStart = nowSec / rule.windowSeconds() * rule.windowSeconds();
        String key = "ratelimit:" + rule.bucketKey() + ":" + windowStart;
        // 过期时间留 1 秒缓冲，避免窗口边界瞬间过期导致计数丢失
        Long count = redisTemplate.execute(INCREMENT_SCRIPT, List.of(key),
                String.valueOf(rule.windowSeconds() + 1));
        return count != null && count <= rule.limit();
    }

    /** 本地固定窗口：窗口内计数未超阈值则放行并 +1，窗口过期即重置。 */
    private boolean tryAcquireLocal(Rule rule) {
        long nowSec = System.currentTimeMillis() / 1000;
        Bucket bucket = buckets.compute(rule.bucketKey(), (k, existing) -> {
            if (existing == null || nowSec - existing.windowStart >= rule.windowSeconds()) {
                return new Bucket(nowSec, rule.windowSeconds());
            }
            existing.count++;
            return existing;
        });
        if (buckets.size() > 4096) {
            buckets.entrySet().removeIf(e -> nowSec - e.getValue().windowStart >= e.getValue().windowSeconds);
        }
        return bucket.count <= rule.limit();
    }

    private static final class Bucket {
        private final long windowStart;
        private long count = 1;
        private final int windowSeconds;

        Bucket(long windowStart, int windowSeconds) {
            this.windowStart = windowStart;
            this.windowSeconds = windowSeconds;
        }
    }

    private record Rule(String type, String clientIp, int limit, int windowSeconds) {

        String bucketKey() {
            return type + ":" + clientIp;
        }
    }
}
