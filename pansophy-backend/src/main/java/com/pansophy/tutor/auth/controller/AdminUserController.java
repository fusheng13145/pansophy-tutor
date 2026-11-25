package com.pansophy.tutor.auth.controller;

import com.pansophy.tutor.auth.dto.CreateUserRequest;
import com.pansophy.tutor.auth.dto.ResetPasswordRequest;
import com.pansophy.tutor.auth.dto.SessionView;
import com.pansophy.tutor.auth.dto.UpdateUserRequest;
import com.pansophy.tutor.auth.dto.UserView;
import com.pansophy.tutor.auth.service.AdminUserService;
import com.pansophy.tutor.common.ApiResponse;
import com.pansophy.tutor.security.SecurityUtils;
import jakarta.validation.Valid;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

/** 管理员接口：账号维护、角色分配、会话查看与强制下线。 */
@RestController
@RequestMapping("/api/v1/admin")
@PreAuthorize("hasRole('ADMIN')")
public class AdminUserController {

    private final AdminUserService adminUserService;

    public AdminUserController(AdminUserService adminUserService) {
        this.adminUserService = adminUserService;
    }

    @GetMapping("/users")
    public ApiResponse<List<UserView>> listUsers() {
        return ApiResponse.ok(adminUserService.list());
    }

    @PostMapping("/users")
    public ApiResponse<UserView> createUser(@Valid @RequestBody CreateUserRequest request) {
        return ApiResponse.ok(adminUserService.create(request));
    }

    @PutMapping("/users/{id}")
    public ApiResponse<UserView> updateUser(@PathVariable Long id,
                                            @Valid @RequestBody UpdateUserRequest request) {
        return ApiResponse.ok(adminUserService.update(id, request, SecurityUtils.currentUserId()));
    }

    @PostMapping("/users/{id}/password")
    public ApiResponse<Void> resetPassword(@PathVariable Long id,
                                           @Valid @RequestBody ResetPasswordRequest request) {
        adminUserService.resetPassword(id, request);
        return ApiResponse.ok(null);
    }

    @GetMapping("/sessions")
    public ApiResponse<List<SessionView>> listSessions() {
        return ApiResponse.ok(adminUserService.listSessions());
    }

    @PostMapping("/sessions/{id}/revoke")
    public ApiResponse<Void> revokeSession(@PathVariable Long id) {
        adminUserService.revokeSession(id);
        return ApiResponse.ok(null);
    }
}
