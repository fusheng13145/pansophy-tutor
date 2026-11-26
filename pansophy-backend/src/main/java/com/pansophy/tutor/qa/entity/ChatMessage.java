package com.pansophy.tutor.qa.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.time.LocalDateTime;

/**
 * 问答消息：user-用户提问 / assistant-助教回答。assistant 消息的溯源来源以 JSON 字符串落库，
 * model 记录生成所用模型；deleted 为逻辑删除标记。
 */
@Data
@TableName("chat_messages")
public class ChatMessage {

    @TableId(type = IdType.AUTO)
    private Long id;

    @TableField("session_uid")
    private String sessionUid;

    /** 角色：user-用户，assistant-助教。 */
    private String role;

    private String content;

    /** 溯源来源列表（JSON 序列化），仅 assistant 消息写入。 */
    private String sources;

    private String model;

    /** 逻辑删除：0-未删，1-已删。 */
    private Integer deleted;

    @TableField("created_at")
    private LocalDateTime createdAt;
}
