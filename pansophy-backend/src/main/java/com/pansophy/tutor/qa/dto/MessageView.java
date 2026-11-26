package com.pansophy.tutor.qa.dto;

import com.pansophy.tutor.engine.SourceCitation;

import java.time.LocalDateTime;
import java.util.List;

/**
 * 单条历史消息视图（QA-7）。
 *
 * @param role      角色：user / assistant
 * @param content   消息正文
 * @param sources   溯源条目（仅 assistant 消息，可为空）
 * @param createdAt 消息落库时间
 */
public record MessageView(
        String role,
        String content,
        List<SourceCitation> sources,
        LocalDateTime createdAt
) {
}
