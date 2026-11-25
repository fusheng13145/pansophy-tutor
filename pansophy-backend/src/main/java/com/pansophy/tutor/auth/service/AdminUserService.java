package com.pansophy.tutor.auth.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.pansophy.tutor.auth.dto.CreateUserRequest;
import com.pansophy.tutor.auth.dto.ResetPasswordRequest;
import com.pansophy.tutor.auth.dto.SessionView;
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
import com.pansophy.tutor.security.Role;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;

/**
 * 管理员侧账号与会话管理（AU-2 / AU-3 / AU-5）：
 * 用户创建、编辑、停用、角色分配、密码重置，会话查看与强制下线。
 * 角色 / 状态变更在库内即时生效，下一次请求由过滤器实时加载。
 */
@Service
public class AdminUserService {

    private final UserMapper userMapper;
    private final UserSessionMapper sessionMapper;
    private final PasswordEncoder passwordEncoder;
    private final PasswordPolicy passwordPolicy;

    public AdminUserService(UserMapper userMapper, UserSessionMapper sessionMapper,
                            PasswordEncoder passwordEncoder, PasswordPolicy passwordPolicy) {
        this.userMapper = userMapper;
        this.sessionMapper = sessionMapper;
        this.passwordEncoder = passwordEncoder;
        this.passwordPolicy = passwordPolicy;
    }

    public List<UserView> list() {
        return userMapper.selectList(new LambdaQueryWrapper<User>()
                        .orderByAsc(User::getId))
                .stream()
                .map(UserView::from)
                .toList();
    }

    public UserView create(CreateUserRequest request) {
        String username = request.username().trim();
        if (userMapper.selectCount(new LambdaQueryWrapper<User>().eq(User::getUsername, username)) > 0) {
            throw new BusinessException(ErrorCode.CONFLICT, "账号已存在");
        }
        Role role = Role.fromString(request.role());
        passwordPolicy.validate(request.password());

        User user = new User();
        user.setUsername(username);
        user.setPasswordHash(passwordEncoder.encode(request.password()));
        user.setNickname(request.nickname());
        user.setRole(role.name());
        user.setStatus(UserStatus.ACTIVE.name());
        user.setAvatarUrl(request.avatarUrl());
        userMapper.insert(user);
        return UserView.from(user);
    }

    public UserView update(Long id, UpdateUserRequest request, Long currentUserId) {
        User user = requireUser(id);

        if (request.role() != null && !request.role().isBlank()) {
            Role role = Role.fromString(request.role());
            // 职责分离：管理员不可停用自己，也不可把自己降权，避免锁死管理入口。
            if (id.equals(currentUserId) && role != Role.ADMIN) {
                throw new BusinessException(ErrorCode.FORBIDDEN, "不能将自己降级");
            }
            user.setRole(role.name());
        }
        if (request.status() != null && !request.status().isBlank()) {
            UserStatus status = parseStatus(request.status());
            if (id.equals(currentUserId) && status == UserStatus.DISABLED) {
                throw new BusinessException(ErrorCode.FORBIDDEN, "不能停用自己");
            }
            user.setStatus(status.name());
        }
        if (request.nickname() != null) {
            user.setNickname(request.nickname());
        }
        userMapper.updateById(user);
        return UserView.from(user);
    }

    public void resetPassword(Long id, ResetPasswordRequest request) {
        User user = requireUser(id);
        passwordPolicy.validate(request.newPassword());
        user.setPasswordHash(passwordEncoder.encode(request.newPassword()));
        userMapper.updateById(user);
    }

    public List<SessionView> listSessions() {
        List<UserSession> sessions = sessionMapper.selectList(new LambdaQueryWrapper<UserSession>()
                .orderByDesc(UserSession::getCreatedAt));
        if (sessions.isEmpty()) {
            return List.of();
        }
        Set<Long> userIds = sessions.stream().map(UserSession::getUserId).collect(Collectors.toSet());
        Map<Long, String> usernameMap = userMapper.selectBatchIds(userIds).stream()
                .collect(Collectors.toMap(User::getId, User::getUsername));
        return sessions.stream()
                .map(session -> SessionView.from(session, usernameMap.get(session.getUserId())))
                .toList();
    }

    /** 管理员强制下线：吊销指定会话，令牌在下次请求即被过滤器拒绝。 */
    public void revokeSession(Long sessionId) {
        UserSession session = sessionMapper.selectById(sessionId);
        if (session == null) {
            throw new BusinessException(ErrorCode.NOT_FOUND, "会话不存在");
        }
        if (SessionStatus.ACTIVE.name().equals(session.getStatus())) {
            session.setStatus(SessionStatus.REVOKED.name());
            sessionMapper.updateById(session);
        }
    }

    private User requireUser(Long id) {
        User user = userMapper.selectById(id);
        if (user == null) {
            throw new BusinessException(ErrorCode.NOT_FOUND, "用户不存在");
        }
        return user;
    }

    private UserStatus parseStatus(String value) {
        for (UserStatus status : UserStatus.values()) {
            if (status.name().equalsIgnoreCase(value)) {
                return status;
            }
        }
        throw new BusinessException(ErrorCode.BAD_REQUEST, "非法账户状态：" + value);
    }
}
