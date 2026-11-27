package com.pansophy.tutor.path.dto;

import jakarta.validation.constraints.NotBlank;

/**
 * 节点学习状态更新请求（LP-4）。
 *
 * @param status NOT_STARTED / LEARNING / LEARNED
 */
public record NodeStatusRequest(@NotBlank(message = "学习状态不能为空") String status) {
}
