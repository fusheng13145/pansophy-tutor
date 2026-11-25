package com.pansophy.tutor.auth.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.pansophy.tutor.auth.dto.LoginRequest;
import com.pansophy.tutor.auth.dto.LoginResponse;
import com.pansophy.tutor.auth.dto.UserView;
import com.pansophy.tutor.auth.entity.LoginLog;
import com.pansophy.tutor.auth.entity.LoginStatus;
import com.pansophy.tutor.auth.entity.SessionStatus;
import com.pansophy.tutor.auth.entity.User;
import com.pansophy.tutor.auth.entity.UserSession;
import com.pansophy.tutor.auth.entity.UserStatus;
import com.pansophy.tutor.auth.mapper.LoginLogMapper;
import com.pansophy.tutor.auth.mapper.UserMapper;
import com.pansophy.tutor.auth.mapper.UserSessionMapper;
import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;
import com.pansophy.tutor.common.web.ClientInfo;
import com.pansophy.tutor.security.JwtTokenProvider;
import io.jsonwebtoken.Claims;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;

import java.time.LocalDateTime;

/**
 * 认证服务：登录签发会话、登出吊销会话、当前用户查询。
 * 登录失败与成功均写 login_logs；审计写失败不反噬认证主流程。
 */
@Service
public class AuthService {

    private static final Logger log = LoggerFactory.getLogger(AuthService.class);

    private final UserMapper userMapper;
    private final UserSessionMapper sessionMapper;
    private final LoginLogMapper loginLogMapper;
    private final JwtTokenProvider tokenProvider;
    private final PasswordEncoder passwordEncoder;

    public AuthService(UserMapper userMapper, UserSessionMapper sessionMapper,
                       LoginLogMapper loginLogMapper, JwtTokenProvider tokenProvider,
                       PasswordEncoder passwordEncoder) {
        this.userMapper = userMapper;
        this.sessionMapper = sessionMapper;
        this.loginLogMapper = loginLogMapper;
        this.tokenProvider = tokenProvider;
        this.passwordEncoder = passwordEncoder;
    }

    public LoginResponse login(LoginRequest request, ClientInfo client) {
        String username = request.username().trim();
        User user = userMapper.selectOne(new LambdaQueryWrapper<User>()
                .eq(User::getUsername, username));

        if (user == null) {
            saveLog(null, username, LoginStatus.FAILURE, client, "用户不存在");
            throw new BusinessException(ErrorCode.UNAUTHORIZED, "用户名或密码错误");
        }
        if (!UserStatus.ACTIVE.name().equals(user.getStatus())) {
            saveLog(user.getId(), user.getUsername(), LoginStatus.FAILURE, client, "账号已禁用");
            throw new BusinessException(ErrorCode.FORBIDDEN, "账号已被禁用");
        }
        if (!passwordEncoder.matches(request.password(), user.getPasswordHash())) {
            saveLog(user.getId(), user.getUsername(), LoginStatus.FAILURE, client, "密码错误");
            throw new BusinessException(ErrorCode.UNAUTHORIZED, "用户名或密码错误");
        }

        LocalDateTime now = LocalDateTime.now();
        String jti = tokenProvider.generateJti();
        String token = tokenProvider.createToken(user.getId(), user.getUsername(), jti);

        UserSession session = new UserSession();
        session.setUserId(user.getId());
        session.setSessionUid(jti);
        session.setTokenHash(JwtTokenProvider.sha256Hex(token));
        session.setDevice(client.device());
        session.setIpAddress(client.ip());
        session.setUserAgent(truncate(client.userAgent(), 500));
        session.setStatus(SessionStatus.ACTIVE.name());
        session.setExpiresAt(now.plusSeconds(tokenProvider.getExpirationSeconds()));
        session.setLastActivityAt(now);
        sessionMapper.insert(session);

        user.setLastLoginAt(now);
        userMapper.updateById(user);

        saveLog(user.getId(), user.getUsername(), LoginStatus.SUCCESS, client, null);
        return new LoginResponse(token, tokenProvider.getExpirationSeconds(), UserView.from(user));
    }

    /** 吊销当前令牌对应会话；令牌无效时幂等返回。 */
    public void logout(String token, Long currentUserId) {
        if (token == null || token.isBlank()) {
            return;
        }
        try {
            Claims claims = tokenProvider.parse(token);
            String jti = tokenProvider.getJti(claims);
            UserSession session = sessionMapper.selectOne(new LambdaQueryWrapper<UserSession>()
                    .eq(UserSession::getSessionUid, jti));
            if (session != null && SessionStatus.ACTIVE.name().equals(session.getStatus())) {
                session.setStatus(SessionStatus.REVOKED.name());
                sessionMapper.updateById(session);
            }
        } catch (Exception e) {
            log.warn("登出令牌解析失败，按已登出处理：{}", e.getMessage());
        }
    }

    public UserView me(Long userId) {
        User user = userMapper.selectById(userId);
        if (user == null) {
            throw new BusinessException(ErrorCode.NOT_FOUND, "用户不存在");
        }
        return UserView.from(user);
    }

    private void saveLog(Long userId, String username, LoginStatus status, ClientInfo client, String reason) {
        try {
            LoginLog loginLog = new LoginLog();
            loginLog.setUserId(userId);
            loginLog.setUsername(username);
            loginLog.setLoginStatus(status.name());
            loginLog.setIpAddress(client.ip());
            loginLog.setUserAgent(truncate(client.userAgent(), 500));
            loginLog.setFailureReason(truncate(reason, 500));
            loginLogMapper.insert(loginLog);
        } catch (RuntimeException e) {
            log.warn("写入登录日志失败（不影响认证结果）：{}", e.getMessage());
        }
    }

    private static String truncate(String value, int max) {
        if (value == null) {
            return null;
        }
        return value.length() <= max ? value : value.substring(0, max);
    }
}
