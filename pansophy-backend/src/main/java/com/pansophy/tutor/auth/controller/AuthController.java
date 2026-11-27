package com.pansophy.tutor.auth.controller;

import com.pansophy.tutor.auth.dto.LoginRequest;
import com.pansophy.tutor.auth.dto.LoginResponse;
import com.pansophy.tutor.auth.dto.RegisterRequest;
import com.pansophy.tutor.auth.dto.UserView;
import com.pansophy.tutor.auth.service.AuthService;
import com.pansophy.tutor.common.ApiResponse;
import com.pansophy.tutor.common.web.ClientInfo;
import com.pansophy.tutor.common.web.TrustedClientIpResolver;
import com.pansophy.tutor.security.SecurityUtils;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** 认证接口：登录、登出、当前用户。 */
@RestController
@RequestMapping("/api/v1/auth")
public class AuthController {

    private static final String BEARER_PREFIX = "Bearer ";

    private final AuthService authService;
    private final TrustedClientIpResolver clientIpResolver;

    public AuthController(AuthService authService, TrustedClientIpResolver clientIpResolver) {
        this.authService = authService;
        this.clientIpResolver = clientIpResolver;
    }

    @PostMapping("/login")
    public ApiResponse<LoginResponse> login(@Valid @RequestBody LoginRequest request,
                                            HttpServletRequest servletRequest) {
        return ApiResponse.ok(authService.login(request, ClientInfo.from(servletRequest, clientIpResolver)));
    }

    @PostMapping("/register")
    public ApiResponse<LoginResponse> register(@Valid @RequestBody RegisterRequest request,
                                                HttpServletRequest servletRequest) {
        return ApiResponse.ok(authService.register(request, ClientInfo.from(servletRequest, clientIpResolver)));
    }

    @PostMapping("/logout")
    public ApiResponse<Void> logout(@RequestHeader(value = "Authorization", required = false)
                                    String authorization) {
        authService.logout(stripBearer(authorization), SecurityUtils.currentUserId());
        return ApiResponse.ok(null);
    }

    @GetMapping("/me")
    public ApiResponse<UserView> me() {
        return ApiResponse.ok(authService.me(SecurityUtils.currentUserId()));
    }

    private String stripBearer(String authorization) {
        if (authorization != null && authorization.startsWith(BEARER_PREFIX)) {
            return authorization.substring(BEARER_PREFIX.length()).trim();
        }
        return null;
    }
}
