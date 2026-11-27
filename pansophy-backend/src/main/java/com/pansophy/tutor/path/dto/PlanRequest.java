package com.pansophy.tutor.path.dto;

import jakarta.validation.constraints.NotBlank;

/**
 * 生成学习路径请求（LP-1）。
 *
 * @param target 目标知识点名称（图谱节点标准名或别名）
 */
public record PlanRequest(@NotBlank(message = "目标知识点不能为空") String target) {
}
