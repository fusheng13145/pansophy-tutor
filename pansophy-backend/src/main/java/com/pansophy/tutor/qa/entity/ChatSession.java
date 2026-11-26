package com.pansophy.tutor.qa.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.time.LocalDateTime;

/**
 * AI 问答会话：归属登录用户，可绑定课程（通识会话 courseId 为空）。
 * 业务标识 sessionUid 对外暴露，避免暴露自增主键；deleted 为逻辑删除标记。
 */
@Data
@TableName("chat_sessions")
public class ChatSession {

    @TableId(type = IdType.AUTO)
    private Long id;

    /** 业务会话 ID（UUID），唯一，对外暴露。 */
    @TableField("session_uid")
    private String sessionUid;

    @TableField("user_id")
    private Long userId;

    /** 关联课程 ID；null 表示通识问答会话。 */
    @TableField("course_id")
    private Long courseId;

    private String title;

    @TableField("message_count")
    private Integer messageCount;

    /** 逻辑删除：0-未删，1-已删。 */
    private Integer deleted;

    @TableField("created_at")
    private LocalDateTime createdAt;

    @TableField("updated_at")
    private LocalDateTime updatedAt;
}
