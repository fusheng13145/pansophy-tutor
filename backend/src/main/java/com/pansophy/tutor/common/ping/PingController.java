package com.pansophy.tutor.common.ping;

import com.pansophy.tutor.common.ApiResponse;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * 骨架连通性探针，仅用于初始化阶段验证服务可启动。
 */
@RestController
@RequestMapping("/api/v1/ping")
public class PingController {

    @GetMapping
    public ApiResponse<String> ping() {
        return ApiResponse.ok("pong");
    }
}
