package com.pansophy.tutor.path.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.time.LocalDateTime;

/**
 * 学习路径：归属登录学生，绑定课程与目标知识点；图谱节点标识存 Neo4j 标准名。
 *
 * <p>首版路径结构由引擎按前驱依赖实时反查生成，本实体只留存路径身份、目标与学习状态；
 * 路径级 COMPLETED 由节点全部已学推导，不主动写放弃 / 暂停状态机。</p>
 */
@Data
@TableName("learning_paths")
public class LearningPath {

    @TableId(type = IdType.AUTO)
    private Long id;

    /** 业务路径 ID（UUID），唯一，对外暴露。 */
    @TableField("path_uid")
    private String pathUid;

    @TableField("user_id")
    private Long userId;

    @TableField("course_id")
    private Long courseId;

    /** 目标知识点标识（图谱节点标准名）。 */
    @TableField("target_ref")
    private String targetRef;

    private String title;

    /** 路径状态：IN_PROGRESS-进行中，COMPLETED-已完成，ABANDONED-已放弃。 */
    private String status;

    @TableField("created_at")
    private LocalDateTime createdAt;

    @TableField("updated_at")
    private LocalDateTime updatedAt;
}
