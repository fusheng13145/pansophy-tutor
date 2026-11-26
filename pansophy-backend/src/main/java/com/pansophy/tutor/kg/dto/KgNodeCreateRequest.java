package com.pansophy.tutor.kg.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

import java.util.List;

/** 手动录入知识点请求（CR-2）。 */
public record KgNodeCreateRequest(
        @NotBlank(message = "知识点名称不能为空")
        @Size(max = 200, message = "知识点名称长度不能超过 200")
        String name,

        String definition,

        /** 受控类型：COURSE / CHAPTER / CONCEPT / SUB_CONCEPT，缺省 CONCEPT。 */
        String type,

        List<String> aliases,

        String chapter,

        String chapterRef
) {
}
