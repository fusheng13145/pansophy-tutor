package com.pansophy.tutor.security;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.pansophy.tutor.auth.entity.SessionStatus;
import com.pansophy.tutor.auth.entity.User;
import com.pansophy.tutor.auth.entity.UserSession;
import com.pansophy.tutor.auth.entity.UserStatus;
import com.pansophy.tutor.auth.mapper.UserMapper;
import com.pansophy.tutor.auth.mapper.UserSessionMapper;
import io.jsonwebtoken.Claims;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.lang.NonNull;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;
import java.time.LocalDateTime;
import java.util.List;

/**
 * 每请求解析 JWT：校验签名 / 过期 → 会话未被吊销 → 账户未被禁用，
 * 角色等授权属性实时取自用户表，再写入安全上下文。
 * 任何校验不通过都不建立认证上下文，交由后续授权规则统一拒绝（401/403）。
 */
@Component
public class JwtAuthFilter extends OncePerRequestFilter {

    private static final Logger log = LoggerFactory.getLogger(JwtAuthFilter.class);
    private static final String BEARER_PREFIX = "Bearer ";

    private final JwtTokenProvider tokenProvider;
    private final UserMapper userMapper;
    private final UserSessionMapper sessionMapper;

    public JwtAuthFilter(JwtTokenProvider tokenProvider, UserMapper userMapper,
                          UserSessionMapper sessionMapper) {
        this.tokenProvider = tokenProvider;
        this.userMapper = userMapper;
        this.sessionMapper = sessionMapper;
    }

    @Override
    protected void doFilterInternal(@NonNull HttpServletRequest request,
                                    @NonNull HttpServletResponse response,
                                    @NonNull FilterChain chain) throws ServletException, IOException {
        String token = extractToken(request);
        if (token != null) {
            try {
                Claims claims = tokenProvider.parse(token);
                Long userId = tokenProvider.getUserId(claims);
                String jti = tokenProvider.getJti(claims);

                UserSession session = sessionMapper.selectOne(new LambdaQueryWrapper<UserSession>()
                        .eq(UserSession::getSessionUid, jti));
                if (session == null || !SessionStatus.ACTIVE.name().equals(session.getStatus())
                        || session.getExpiresAt().isBefore(LocalDateTime.now())) {
                    log.warn("[JwtAuth] 会话不存在或已失效：jti={}", jti);
                    chain.doFilter(request, response);
                    return;
                }

                User user = userMapper.selectById(userId);
                if (user == null || !UserStatus.ACTIVE.name().equals(user.getStatus())) {
                    log.warn("[JwtAuth] 用户不存在或已禁用：userId={}", userId);
                    chain.doFilter(request, response);
                    return;
                }

                CurrentUser principal = new CurrentUser(user.getId(), user.getUsername(), user.getRole());
                var authority = new SimpleGrantedAuthority("ROLE_" + user.getRole());
                var authentication = new UsernamePasswordAuthenticationToken(
                        principal, null, List.of(authority));
                SecurityContextHolder.getContext().setAuthentication(authentication);
            } catch (Exception e) {
                log.warn("[JwtAuth] 令牌解析失败，按未认证处理：{}", e.getMessage());
            }
        }
        chain.doFilter(request, response);
    }

    private String extractToken(HttpServletRequest request) {
        String header = request.getHeader("Authorization");
        if (header != null && header.startsWith(BEARER_PREFIX)) {
            return header.substring(BEARER_PREFIX.length()).trim();
        }
        return null;
    }
}
