package com.pansophy.tutor.kg.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotEmpty;

import java.util.List;

/** 同义 / 重复知识点合并请求（CR-3）。 */
public record KgMergeRequest(
        @NotBlank(message = "保留知识点不能为空")
        String primary,

        @NotEmpty(message = "待合并知识点不能为空")
        List<String> duplicates
) {
}
