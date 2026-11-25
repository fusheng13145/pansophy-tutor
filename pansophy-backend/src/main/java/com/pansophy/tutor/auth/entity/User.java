package com.pansophy.tutor.auth.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.time.LocalDateTime;

/**
 * 用户表实体：账号、BCrypt 密码摘要、角色与状态。
 * 密码摘要不回显到前端视图。
 */
@Data
@TableName("users")
public class User {

    @TableId(type = IdType.AUTO)
    private Long id;

    private String username;

    @TableField("password_hash")
    private String passwordHash;

    private String nickname;

    /** 角色：STUDENT / TEACHER / ADMIN。 */
    private String role;

    /** 状态：ACTIVE / DISABLED。 */
    private String status;

    @TableField("avatar_url")
    private String avatarUrl;

    @TableField("last_login_at")
    private LocalDateTime lastLoginAt;

    @TableField("created_at")
    private LocalDateTime createdAt;

    @TableField("updated_at")
    private LocalDateTime updatedAt;
}
