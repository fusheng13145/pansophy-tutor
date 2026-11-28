package com.pansophy.tutor.qa.dto;

import jakarta.validation.constraints.NotBlank;

/**
 * 问答请求（QA-1 / QA-5 / QA-7）。
 *
 * @param question  用户问题
 * @param courseId  课程主键；为空表示通识问答，不限定课程语料
 * @param chapterId 章节定位，可选
 * @param sessionId 会话业务 ID；为空表示新建会话，非空表示在已有会话上续问。
 *                  对话历史由后端从会话记录回灌，调用方无需透传 history。
 * @param mode      问答模式：hybrid（混合）/ graph（仅图谱）/ vector（仅向量）/ llm（仅大模型）。
 * @param temperature 生成温度（0~1），为空使用服务端默认值。
 */
public record QaAskRequest(
        @NotBlank(message = "问题不能为空") String question,
        Long courseId,
        Long chapterId,
        String sessionId,
        String mode,
        Double temperature
) {
    /** 兼容旧调用：未指定模式与温度时按混合检索、服务端默认温度处理。 */
    public QaAskRequest(String question, Long courseId, Long chapterId, String sessionId) {
        this(question, courseId, chapterId, sessionId, "hybrid", null);
    }
}
