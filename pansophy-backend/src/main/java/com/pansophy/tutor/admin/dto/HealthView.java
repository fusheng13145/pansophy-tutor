package com.pansophy.tutor.admin.dto;

import java.util.List;

/** 健康状态视图：业务服务自身状态 + 关键依赖可用状态。 */
public record HealthView(String service, String status, List<Dependency> dependencies) {

    /** 单个依赖的探测结果：UP / DOWN / UNKNOWN。 */
    public record Dependency(String name, String status, String detail) {
    }

    public static HealthView of(String service, String status, List<Dependency> dependencies) {
        return new HealthView(service, status, dependencies);
    }
}
