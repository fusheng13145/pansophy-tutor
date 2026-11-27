package com.pansophy.tutor.auth.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.pansophy.tutor.auth.dto.LoginRequest;
import com.pansophy.tutor.auth.dto.LoginResponse;
import com.pansophy.tutor.auth.dto.RegisterRequest;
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
import com.pansophy.tutor.security.LoginThrottleGuard;
import com.pansophy.tutor.security.Role;
import io.jsonwebtoken.Claims;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;

import java.time.LocalDateTime;

/**
 * 认证服务：登录签发会话、自助注册、登出吊销会话、当前用户查询。
 * 注册角色由系统强制为 STUDENT，调用方不能指定角色；登录成功 / 失败均写 login_logs。
 */
@Service
public class AuthService {

    private static final Logger log = LoggerFactory.getLogger(AuthService.class);

    private final UserMapper userMapper;
    private final UserSessionMapper sessionMapper;
    private final LoginLogMapper loginLogMapper;
    private final JwtTokenProvider tokenProvider;
    private final PasswordEncoder passwordEncoder;
    private final PasswordPolicy passwordPolicy;
    private final LoginThrottleGuard loginThrottle;

    public AuthService(UserMapper userMapper, UserSessionMapper sessionMapper,
                       LoginLogMapper loginLogMapper, JwtTokenProvider tokenProvider,
                       PasswordEncoder passwordEncoder, PasswordPolicy passwordPolicy,
                       LoginThrottleGuard loginThrottle) {
        this.userMapper = userMapper;
        this.sessionMapper = sessionMapper;
        this.loginLogMapper = loginLogMapper;
        this.tokenProvider = tokenProvider;
        this.passwordEncoder = passwordEncoder;
        this.passwordPolicy = passwordPolicy;
        this.loginThrottle = loginThrottle;
    }

    /**
     * 登录：先做 (IP, 账户) 节流前置校验，再查用户与校验密码。
     *
     * <p>节流放在查库之前，既省掉被爆破时的数据库压力，也避免"用户不存在"这一分支成为免计数通道。</p>
     */
    public LoginResponse login(LoginRequest request, ClientInfo client) {
        String username = request.username().trim();
        loginThrottle.assertNotThrottled(client, username);

        User user = userMapper.selectOne(new LambdaQueryWrapper<User>()
                .eq(User::getUsername, username));

        if (user == null) {
            saveLog(null, username, LoginStatus.FAILURE, client, "用户不存在");
            recordFailureOrReject(client, username, null);
            throw new BusinessException(ErrorCode.UNAUTHORIZED, "用户名或密码错误");
        }
        if (!UserStatus.ACTIVE.name().equals(user.getStatus())) {
            saveLog(user.getId(), user.getUsername(), LoginStatus.FAILURE, client, "账号已禁用");
            throw new BusinessException(ErrorCode.FORBIDDEN, "账号已被禁用");
        }
        if (!passwordEncoder.matches(request.password(), user.getPasswordHash())) {
            saveLog(user.getId(), user.getUsername(), LoginStatus.FAILURE, client, "密码错误");
            recordFailureOrReject(client, username, user);
            throw new BusinessException(ErrorCode.UNAUTHORIZED, "用户名或密码错误");
        }

        loginThrottle.clearFailures(client, username);
        LoginResponse response = issueSession(user, client);
        saveLog(user.getId(), user.getUsername(), LoginStatus.SUCCESS, client, null);
        return response;
    }

    /**
     * 记一次失败；本次失败刚好达到阈值时直接抛 429，让调用方感知"已被限流"而非继续返回泛化的凭据错误。
     *
     * @param user 命中的用户，可为 null（用户不存在场景），仅用于日志排查
     */
    private void recordFailureOrReject(ClientInfo client, String username, User user) {
        boolean reached = loginThrottle.recordFailure(client, username);
        if (reached) {
            log.warn("登录失败次数达阈值，触发限流：account={} userExists={}", username, user != null);
            throw new BusinessException(ErrorCode.TOO_MANY_REQUESTS, loginThrottle.throttleMessage());
        }
    }

    /** 自助注册：强制学生角色，注册成功后直接建立会话。 */
    public LoginResponse register(RegisterRequest request, ClientInfo client) {
        String username = request.username().trim();
        if (userMapper.selectCount(new LambdaQueryWrapper<User>().eq(User::getUsername, username)) > 0) {
            throw new BusinessException(ErrorCode.CONFLICT, "账号已存在");
        }
        passwordPolicy.validate(request.password());

        User user = new User();
        user.setUsername(username);
        user.setPasswordHash(passwordEncoder.encode(request.password()));
        user.setNickname(request.nickname());
        user.setRole(Role.STUDENT.name());
        user.setStatus(UserStatus.ACTIVE.name());
        userMapper.insert(user);

        LoginResponse response = issueSession(user, client);
        saveLog(user.getId(), user.getUsername(), LoginStatus.SUCCESS, client, "自助注册");
        return response;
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

    /** 签发令牌、落会话记录并刷新最近登录时间。 */
    private LoginResponse issueSession(User user, ClientInfo client) {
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

        return new LoginResponse(token, tokenProvider.getExpirationSeconds(), UserView.from(user));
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
