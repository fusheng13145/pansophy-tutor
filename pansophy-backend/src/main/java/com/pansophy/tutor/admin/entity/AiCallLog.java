package com.pansophy.tutor.admin.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.time.LocalDateTime;

/**
 * AI 调用用量日志：记录问答等模型调用的用户、课程、场景与 token 用量，支撑配额与成本分析。
 */
@Data
@TableName("ai_call_logs")
public class AiCallLog {

    @TableId(type = IdType.AUTO)
    private Long id;

    @TableField("user_id")
    private Long userId;

    @TableField("course_id")
    private Long courseId;

    @TableField("session_uid")
    private String sessionUid;

    /** 业务场景：QA_ASK / QA_CONTINUE / LEARNING_PATH / GRAPH_EXTRACT 等。 */
    private String scene;

    private String provider;

    private String model;

    @TableField("prompt_tokens")
    private Integer promptTokens;

    @TableField("completion_tokens")
    private Integer completionTokens;

    @TableField("duration_ms")
    private Integer durationMs;

    /** 1-成功，0-失败或降级兜底。 */
    private Integer success;

    @TableField("error_msg")
    private String errorMsg;

    @TableField("created_at")
    private LocalDateTime createdAt;
}
