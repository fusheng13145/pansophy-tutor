package com.pansophy.tutor.course.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.time.LocalDateTime;

/**
 * 课程：知识库语料与图谱的归属边界；owner 为授课教师（可空表示尚未指派）。
 */
@Data
@TableName("courses")
public class Course {

    @TableId(type = IdType.AUTO)
    private Long id;

    private String name;

    /** 课程编号，唯一。 */
    private String code;

    private String description;

    @TableField("owner_id")
    private Long ownerId;

    /** 状态：ACTIVE-进行中，INACTIVE-已结课。 */
    private String status;

    @TableField("created_at")
    private LocalDateTime createdAt;

    @TableField("updated_at")
    private LocalDateTime updatedAt;
}
