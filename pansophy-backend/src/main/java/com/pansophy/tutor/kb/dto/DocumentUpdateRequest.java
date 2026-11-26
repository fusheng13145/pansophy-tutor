package com.pansophy.tutor.kb.dto;

/** 文档归属与信息更新请求。 */
public record DocumentUpdateRequest(
        String title,
        Long chapterId
) {
}
