package com.pansophy.tutor.auth.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.time.LocalDateTime;

/**
 * 登录日志实体：只追加留痕，不记录密码或令牌明文。
 */
@Data
@TableName("login_logs")
public class LoginLog {

    @TableId(type = IdType.AUTO)
    private Long id;

    @TableField("user_id")
    private Long userId;

    private String username;

    /** 结果：SUCCESS / FAILURE。 */
    @TableField("login_status")
    private String loginStatus;

    @TableField("ip_address")
    private String ipAddress;

    @TableField("user_agent")
    private String userAgent;

    @TableField("failure_reason")
    private String failureReason;

    @TableField("created_at")
    private LocalDateTime createdAt;
}
