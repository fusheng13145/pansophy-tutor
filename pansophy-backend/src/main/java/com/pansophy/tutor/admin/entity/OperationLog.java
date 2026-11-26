package com.pansophy.tutor.admin.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.time.LocalDateTime;

/**
 * 操作审计日志：只追加，记录关键管理操作与敏感读写行为；不记密码 / Key 等敏感信息。
 */
@Data
@TableName("operation_logs")
public class OperationLog {

    @TableId(type = IdType.AUTO)
    private Long id;

    @TableField("user_id")
    private Long userId;

    private String username;

    /** 功能模块。 */
    private String module;

    /** 操作类型：CREATE / UPDATE / DELETE / STATE_CHANGE / IMPORT / EXPORT / EXECUTE。 */
    private String action;

    private String target;

    @TableField("target_id")
    private String targetId;

    private String ip;

    @TableField("user_agent")
    private String userAgent;

    private String method;

    private String params;

    @TableField("duration_ms")
    private Long durationMs;

    /** 结果：SUCCESS / FAILED。 */
    private String status;

    @TableField("error_msg")
    private String errorMsg;

    @TableField("created_at")
    private LocalDateTime createdAt;
}
