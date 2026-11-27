package com.pansophy.tutor.path.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.time.LocalDateTime;

/**
 * 学习路径节点：路径上的知识点引用与学习状态。
 * ``nodeRef`` 为图谱节点标准名（Neo4j 标识），不承载图谱主数据。
 */
@Data
@TableName("learning_path_nodes")
public class LearningPathNode {

    @TableId(type = IdType.AUTO)
    private Long id;

    @TableField("path_id")
    private Long pathId;

    /** 知识点标识（图谱节点标准名）。 */
    @TableField("node_ref")
    private String nodeRef;

    /** 路径顺序（由基础到进阶，从 0 起）。 */
    @TableField("order_index")
    private Integer orderIndex;

    /** 学习状态：NOT_STARTED-未学，LEARNING-进行中，LEARNED-已学。 */
    private String status;

    @TableField("created_at")
    private LocalDateTime createdAt;

    @TableField("updated_at")
    private LocalDateTime updatedAt;
}
