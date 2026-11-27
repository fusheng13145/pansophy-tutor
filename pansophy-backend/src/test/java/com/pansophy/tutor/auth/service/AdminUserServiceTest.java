package com.pansophy.tutor.auth.service;

import com.pansophy.tutor.auth.dto.CreateUserRequest;
import com.pansophy.tutor.auth.dto.ResetPasswordRequest;
import com.pansophy.tutor.auth.dto.UpdateUserRequest;
import com.pansophy.tutor.auth.dto.UserView;
import com.pansophy.tutor.auth.entity.SessionStatus;
import com.pansophy.tutor.auth.entity.User;
import com.pansophy.tutor.auth.entity.UserSession;
import com.pansophy.tutor.auth.entity.UserStatus;
import com.pansophy.tutor.auth.mapper.UserMapper;
import com.pansophy.tutor.auth.mapper.UserSessionMapper;
import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.security.crypto.password.PasswordEncoder;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class AdminUserServiceTest {

    private UserMapper userMapper;
    private UserSessionMapper sessionMapper;
    private PasswordEncoder passwordEncoder;
    private AdminUserService service;

    @BeforeEach
    void setUp() {
        userMapper = mock(UserMapper.class);
        sessionMapper = mock(UserSessionMapper.class);
        passwordEncoder = mock(PasswordEncoder.class);
        service = new AdminUserService(userMapper, sessionMapper, passwordEncoder, new PasswordPolicy());
    }

    private User adminUser() {
        User user = new User();
        user.setId(1L);
        user.setUsername("admin");
        user.setRole(com.pansophy.tutor.security.Role.ADMIN.name());
        user.setStatus(UserStatus.ACTIVE.name());
        return user;
    }

    @Test
    void createPersistsActiveUserWithAssignedRole() {
        when(userMapper.selectCount(any())).thenReturn(0L);
        when(passwordEncoder.encode("abc12345")).thenReturn("encoded");

        UserView view = service.create(
                new CreateUserRequest("teacher1", "abc12345", "张老师", "TEACHER", null));

        ArgumentCaptor<User> captor = ArgumentCaptor.forClass(User.class);
        verify(userMapper).insert(captor.capture());
        User saved = captor.getValue();
        assertEquals("teacher1", saved.getUsername());
        assertEquals("TEACHER", saved.getRole());
        assertEquals(UserStatus.ACTIVE.name(), saved.getStatus());
        assertEquals("encoded", saved.getPasswordHash());
        assertEquals("teacher1", view.username());
    }

    @Test
    void createDuplicateUsernameRejectsConflict() {
        when(userMapper.selectCount(any())).thenReturn(1L);

        BusinessException ex = assertThrows(BusinessException.class,
                () -> service.create(new CreateUserRequest("admin", "abc12345", null, "TEACHER", null)));
        assertEquals(ErrorCode.CONFLICT, ex.getCode());
        verify(userMapper, never()).insert(any(User.class));
    }

    @Test
    void updateCannotDowngradeSelf() {
        when(userMapper.selectById(1L)).thenReturn(adminUser());

        BusinessException ex = assertThrows(BusinessException.class,
                () -> service.update(1L, new UpdateUserRequest(null, "STUDENT", null), 1L));
        assertEquals(ErrorCode.FORBIDDEN, ex.getCode());
        verify(userMapper, never()).updateById(any(User.class));
    }

    @Test
    void updateCannotDisableSelf() {
        when(userMapper.selectById(1L)).thenReturn(adminUser());

        BusinessException ex = assertThrows(BusinessException.class,
                () -> service.update(1L, new UpdateUserRequest(null, null, "DISABLED"), 1L));
        assertEquals(ErrorCode.FORBIDDEN, ex.getCode());
        verify(userMapper, never()).updateById(any(User.class));
    }

    @Test
    void resetPasswordUpdatesEncodedHash() {
        when(userMapper.selectById(2L)).thenReturn(adminUser());
        when(passwordEncoder.encode("newpass123")).thenReturn("new-encoded");

        service.resetPassword(2L, new ResetPasswordRequest("newpass123"));

        ArgumentCaptor<User> captor = ArgumentCaptor.forClass(User.class);
        verify(userMapper).updateById(captor.capture());
        assertEquals("new-encoded", captor.getValue().getPasswordHash());
    }

    @Test
    void revokeSessionNotFoundRejects() {
        when(sessionMapper.selectById(99L)).thenReturn(null);

        BusinessException ex = assertThrows(BusinessException.class, () -> service.revokeSession(99L));
        assertEquals(ErrorCode.NOT_FOUND, ex.getCode());
        verify(sessionMapper, never()).updateById(any(UserSession.class));
    }

    @Test
    void revokeSessionRevokesActiveSession() {
        UserSession session = new UserSession();
        session.setId(7L);
        session.setStatus(SessionStatus.ACTIVE.name());
        when(sessionMapper.selectById(7L)).thenReturn(session);

        service.revokeSession(7L);

        assertEquals(SessionStatus.REVOKED.name(), session.getStatus());
        verify(sessionMapper).updateById(session);
    }
}
