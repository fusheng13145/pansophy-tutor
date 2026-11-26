package com.pansophy.tutor.qa.dto;

import java.time.LocalDateTime;

/**
 * 会话列表项视图（QA-7）。
 *
 * @param sessionId    会话业务 ID
 * @param title        会话标题（首条用户提问截取）
 * @param courseId     关联课程 ID；null 为通识会话
 * @param messageCount 消息条数
 * @param lastMessage  末条消息摘要（截断展示）
 * @param createdAt    创建时间
 * @param updatedAt    最近更新时间
 */
public record SessionView(
        String sessionId,
        String title,
        Long courseId,
        Integer messageCount,
        String lastMessage,
        LocalDateTime createdAt,
        LocalDateTime updatedAt
) {
}
