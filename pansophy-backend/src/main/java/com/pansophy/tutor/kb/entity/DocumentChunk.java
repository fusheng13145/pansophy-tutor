package com.pansophy.tutor.kb.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.time.LocalDateTime;

/**
 * 文档分片元数据：正文与出处定位；向量索引引用可重建，不承载向量主数据。
 */
@Data
@TableName("document_chunks")
public class DocumentChunk {

    @TableId(type = IdType.AUTO)
    private Long id;

    @TableField("document_id")
    private Long documentId;

    @TableField("chapter_id")
    private Long chapterId;

    @TableField("chunk_index")
    private Integer chunkIndex;

    private String content;

    @TableField("source_ref")
    private String sourceRef;

    @TableField("vector_ref")
    private String vectorRef;

    @TableField("created_at")
    private LocalDateTime createdAt;
}
