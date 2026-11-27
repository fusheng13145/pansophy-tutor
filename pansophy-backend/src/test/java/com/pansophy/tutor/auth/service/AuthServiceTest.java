package com.pansophy.tutor.auth.service;

import com.pansophy.tutor.auth.dto.LoginRequest;
import com.pansophy.tutor.auth.dto.LoginResponse;
import com.pansophy.tutor.auth.dto.RegisterRequest;
import com.pansophy.tutor.auth.entity.LoginLog;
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
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.security.crypto.password.PasswordEncoder;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class AuthServiceTest {

    private static final ClientInfo CLIENT = new ClientInfo("127.0.0.1", "pytest-agent", "agent");

    private UserMapper userMapper;
    private UserSessionMapper sessionMapper;
    private LoginLogMapper loginLogMapper;
    private JwtTokenProvider tokenProvider;
    private PasswordEncoder passwordEncoder;
    private LoginThrottleGuard loginThrottle;
    private AuthService service;

    @BeforeEach
    void setUp() {
        userMapper = mock(UserMapper.class);
        sessionMapper = mock(UserSessionMapper.class);
        loginLogMapper = mock(LoginLogMapper.class);
        tokenProvider = mock(JwtTokenProvider.class);
        passwordEncoder = mock(PasswordEncoder.class);
        loginThrottle = mock(LoginThrottleGuard.class);
        PasswordPolicy passwordPolicy = new PasswordPolicy();
        service = new AuthService(userMapper, sessionMapper, loginLogMapper,
                tokenProvider, passwordEncoder, passwordPolicy, loginThrottle);

        when(tokenProvider.generateJti()).thenReturn("jti-1");
        when(tokenProvider.createToken(any(), any(), eq("jti-1"))).thenReturn("tok-1");
        when(tokenProvider.getExpirationSeconds()).thenReturn(1800L);
    }

    private User activeUser() {
        User user = new User();
        user.setId(1L);
        user.setUsername("admin");
        user.setPasswordHash("hash");
        user.setRole(Role.ADMIN.name());
        user.setStatus(UserStatus.ACTIVE.name());
        return user;
    }

    @Test
    void loginSuccessIssuesSessionAndWritesSuccessLog() {
        when(userMapper.selectOne(any())).thenReturn(activeUser());
        when(passwordEncoder.matches("123456", "hash")).thenReturn(true);

        LoginResponse response = service.login(new LoginRequest("admin", "123456"), CLIENT);

        assertEquals("tok-1", response.token());
        verify(sessionMapper).insert(any(UserSession.class));
        ArgumentCaptor<LoginLog> logCaptor = ArgumentCaptor.forClass(LoginLog.class);
        verify(loginLogMapper).insert(logCaptor.capture());
        assertEquals("SUCCESS", logCaptor.getValue().getLoginStatus());
        // 成功登录必须清零该 (IP, 账户) 的失败计数，避免历史失败拖累正常用户
        verify(loginThrottle).clearFailures(CLIENT, "admin");
    }

    @Test
    void throttledPairIsRejectedBeforeQueryingUser() {
        doThrow(new BusinessException(ErrorCode.TOO_MANY_REQUESTS, "登录尝试过于频繁，请 15 分钟后再试"))
                .when(loginThrottle).assertNotThrottled(any(), any());

        BusinessException ex = assertThrows(BusinessException.class,
                () -> service.login(new LoginRequest("admin", "123456"), CLIENT));

        assertEquals(ErrorCode.TOO_MANY_REQUESTS, ex.getCode());
        verify(userMapper, never()).selectOne(any());
        verify(passwordEncoder, never()).matches(any(), any());
        verify(loginLogMapper, never()).insert(any(LoginLog.class));
    }

    @Test
    void failureReachingThresholdReturns429InsteadOfGenericCredentialError() {
        when(userMapper.selectOne(any())).thenReturn(activeUser());
        when(passwordEncoder.matches("bad", "hash")).thenReturn(false);
        when(loginThrottle.recordFailure(CLIENT, "admin")).thenReturn(true);
        when(loginThrottle.throttleMessage()).thenReturn("登录尝试过于频繁，请 15 分钟后再试");

        BusinessException ex = assertThrows(BusinessException.class,
                () -> service.login(new LoginRequest("admin", "bad"), CLIENT));

        assertEquals(ErrorCode.TOO_MANY_REQUESTS, ex.getCode());
        // 失败仍要留痕，随后才拒绝
        verify(loginLogMapper).insert(any(LoginLog.class));
        verify(sessionMapper, never()).insert(any(UserSession.class));
    }

    @Test
    void loginWrongPasswordRejectsAndLogsFailureWithoutSession() {
        when(userMapper.selectOne(any())).thenReturn(activeUser());
        when(passwordEncoder.matches("bad", "hash")).thenReturn(false);

        BusinessException ex = assertThrows(BusinessException.class,
                () -> service.login(new LoginRequest("admin", "bad"), CLIENT));
        assertEquals(ErrorCode.UNAUTHORIZED, ex.getCode());

        verify(sessionMapper, never()).insert(any(UserSession.class));
        ArgumentCaptor<LoginLog> logCaptor = ArgumentCaptor.forClass(LoginLog.class);
        verify(loginLogMapper).insert(logCaptor.capture());
        assertEquals("FAILURE", logCaptor.getValue().getLoginStatus());
    }

    @Test
    void loginDisabledUserRejectsForbidden() {
        User disabled = activeUser();
        disabled.setStatus(UserStatus.DISABLED.name());
        when(userMapper.selectOne(any())).thenReturn(disabled);

        BusinessException ex = assertThrows(BusinessException.class,
                () -> service.login(new LoginRequest("admin", "123456"), CLIENT));
        assertEquals(ErrorCode.FORBIDDEN, ex.getCode());
        verify(sessionMapper, never()).insert(any(UserSession.class));
    }

    @Test
    void loginUnknownUserRejectsUnauthorized() {
        when(userMapper.selectOne(any())).thenReturn(null);

        BusinessException ex = assertThrows(BusinessException.class,
                () -> service.login(new LoginRequest("nobody", "123456"), CLIENT));
        assertEquals(ErrorCode.UNAUTHORIZED, ex.getCode());
        verify(loginLogMapper).insert(any(LoginLog.class));
    }

    @Test
    void registerForcesStudentRoleAndCreatesSession() {
        when(userMapper.selectCount(any())).thenReturn(0L);
        when(passwordEncoder.encode("abc12345")).thenReturn("encoded-hash");

        service.register(new RegisterRequest("newbie", "abc12345", "新生"), CLIENT);

        ArgumentCaptor<User> userCaptor = ArgumentCaptor.forClass(User.class);
        verify(userMapper).insert(userCaptor.capture());
        User saved = userCaptor.getValue();
        assertEquals(Role.STUDENT.name(), saved.getRole());
        assertEquals(UserStatus.ACTIVE.name(), saved.getStatus());
        assertEquals("encoded-hash", saved.getPasswordHash());

        ArgumentCaptor<UserSession> sessionCaptor = ArgumentCaptor.forClass(UserSession.class);
        verify(sessionMapper).insert(sessionCaptor.capture());
        assertEquals("jti-1", sessionCaptor.getValue().getSessionUid());
    }

    @Test
    void registerDuplicateUsernameRejectsConflict() {
        when(userMapper.selectCount(any())).thenReturn(1L);

        BusinessException ex = assertThrows(BusinessException.class,
                () -> service.register(new RegisterRequest("admin", "abc12345", null), CLIENT));
        assertEquals(ErrorCode.CONFLICT, ex.getCode());
        verify(userMapper, never()).insert(any(User.class));
    }

    @Test
    void meRejectsMissingUser() {
        when(userMapper.selectById(99L)).thenReturn(null);

        BusinessException ex = assertThrows(BusinessException.class, () -> service.me(99L));
        assertEquals(ErrorCode.NOT_FOUND, ex.getCode());
    }

    @Test
    void logoutRevokesActiveSession() {
        Claims claims = mock(Claims.class);
        when(tokenProvider.parse("tok-1")).thenReturn(claims);
        when(tokenProvider.getJti(claims)).thenReturn("jti-1");

        UserSession session = new UserSession();
        session.setSessionUid("jti-1");
        session.setStatus(SessionStatus.ACTIVE.name());
        when(sessionMapper.selectOne(any())).thenReturn(session);

        service.logout("tok-1", 1L);

        assertEquals(SessionStatus.REVOKED.name(), session.getStatus());
        verify(sessionMapper).updateById(session);
    }
}
