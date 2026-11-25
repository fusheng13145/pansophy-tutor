package com.pansophy.tutor.auth.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.time.LocalDateTime;

/**
 * 用户会话表实体：JWT jti 作为会话标识，支持登出与管理员强制下线。
 */
@Data
@TableName("user_sessions")
public class UserSession {

    @TableId(type = IdType.AUTO)
    private Long id;

    @TableField("user_id")
    private Long userId;

    @TableField("session_uid")
    private String sessionUid;

    @TableField("token_hash")
    private String tokenHash;

    private String device;

    @TableField("ip_address")
    private String ipAddress;

    @TableField("user_agent")
    private String userAgent;

    /** 状态：ACTIVE / REVOKED。 */
    private String status;

    @TableField("expires_at")
    private LocalDateTime expiresAt;

    @TableField("last_activity_at")
    private LocalDateTime lastActivityAt;

    @TableField("created_at")
    private LocalDateTime createdAt;
}
