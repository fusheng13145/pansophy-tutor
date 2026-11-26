package com.pansophy.tutor.kg.dto;

import jakarta.validation.constraints.NotBlank;

/** 关系新增 / 编辑请求（CR-6）。 */
public record KgRelationRequest(
        @NotBlank(message = "起点知识点不能为空")
        String source,

        @NotBlank(message = "终点知识点不能为空")
        String target,

        /** 受控类型：CONTAINS / PRECEDES / SIBLING / RELATED，缺省 RELATED。 */
        String type,

        /** 原始关系标注（留痕）。 */
        String rawLabel,

        Double confidence
) {
}
