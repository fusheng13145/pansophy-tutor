package com.pansophy.tutor.admin.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.time.LocalDateTime;

/**
 * 系统配置：模型提供方、功能开关等基础配置；敏感项加密存储，接口不回显。
 */
@Data
@TableName("system_configs")
public class SystemConfig {

    @TableId(type = IdType.AUTO)
    private Long id;

    @TableField("config_key")
    private String configKey;

    @TableField("config_value")
    private String configValue;

    @TableField("config_group")
    private String configGroup;

    @TableField("sort_order")
    private Integer sortOrder;

    @TableField("config_type")
    private String configType;

    private String description;

    @TableField("is_public")
    private Integer isPublic;

    @TableField("created_at")
    private LocalDateTime createdAt;

    @TableField("updated_at")
    private LocalDateTime updatedAt;
}
