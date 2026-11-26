package com.pansophy.tutor.qa.dto;

import java.time.LocalDateTime;
import java.util.List;

/**
 * 会话详情视图（QA-7）：供前端恢复历史对话。
 *
 * @param sessionId  会话业务 ID
 * @param title      会话标题
 * @param courseId   关联课程 ID；null 为通识会话
 * @param updatedAt  最近更新时间
 * @param messages   按时间升序的消息列表
 */
public record SessionDetailView(
        String sessionId,
        String title,
        Long courseId,
        LocalDateTime updatedAt,
        List<MessageView> messages
) {
}
