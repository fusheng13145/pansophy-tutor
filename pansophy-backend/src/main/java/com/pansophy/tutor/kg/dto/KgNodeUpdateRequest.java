package com.pansophy.tutor.kg.dto;

import java.util.List;

/** 知识点编辑请求（CR-3）：改名、定义、别名与归属章节，各字段可选。 */
public record KgNodeUpdateRequest(
        String newName,
        String definition,
        List<String> aliases,
        String chapter
) {
}
