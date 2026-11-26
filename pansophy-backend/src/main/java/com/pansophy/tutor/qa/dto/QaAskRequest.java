package com.pansophy.tutor.qa.dto;

import jakarta.validation.constraints.NotBlank;

import java.util.List;

/**
 * 问答请求（QA-1 / QA-5）。
 *
 * @param question  用户问题
 * @param courseId  课程主键；为空表示通识问答，不限定课程语料
 * @param chapterId 章节定位，可选
 * @param history   多轮历史消息（T3.5 会话持久化后由会话回灌；本轮先透传）
 */
public record QaAskRequest(
        @NotBlank(message = "问题不能为空") String question,
        Long courseId,
        Long chapterId,
        List<QaMessage> history
) {
}
