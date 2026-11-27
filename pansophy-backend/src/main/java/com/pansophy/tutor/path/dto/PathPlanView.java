package com.pansophy.tutor.path.dto;

import java.util.List;

/**
 * 学习路径规划结果视图（LP-1 ~ LP-4）。
 *
 * @param matched  目标是否对齐到图谱实体；false 时 nodes / edges 为空
 * @param target   命中的目标知识点标准名
 * @param message  未命中或提示信息
 * @param depth    前驱反查深度（跳数）
 * @param nodes    由基础到进阶的有序路径节点
 * @param edges    路径上的前驱依赖边
 */
public record PathPlanView(
        boolean matched,
        String target,
        String message,
        int depth,
        List<PathNodeView> nodes,
        List<PathEdgeView> edges
) {

    public static PathPlanView empty(String message) {
        return new PathPlanView(false, null, message, 0, List.of(), List.of());
    }
}
