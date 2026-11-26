package com.pansophy.tutor.kg.dto;

import jakarta.validation.constraints.NotBlank;

/** 知识点状态流转请求：CANDIDATE / PENDING / APPROVED。 */
public record KgStatusRequest(
        @NotBlank(message = "状态不能为空")
        String status
) {
}
