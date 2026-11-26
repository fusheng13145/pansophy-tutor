package com.pansophy.tutor.kb.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.time.LocalDateTime;

/**
 * 知识库文档元数据：文件本体由 StorageService 落对象存储 / 本地兜底，本表记录归属、版本与处理状态。
 */
@Data
@TableName("documents")
public class Document {

    @TableId(type = IdType.AUTO)
    private Long id;

    @TableField("course_id")
    private Long courseId;

    @TableField("chapter_id")
    private Long chapterId;

    private String title;

    @TableField("file_name")
    private String fileName;

    @TableField("object_key")
    private String objectKey;

    @TableField("file_type")
    private String fileType;

    @TableField("file_size")
    private Long fileSize;

    private Integer version;

    @TableField("uploader_id")
    private Long uploaderId;

    /** 处理状态：PENDING-待解析，PARSED-已解析，READY-可用，FAILED-解析失败。 */
    private String status;

    @TableField("chunk_count")
    private Integer chunkCount;

    @TableField("created_at")
    private LocalDateTime createdAt;

    @TableField("updated_at")
    private LocalDateTime updatedAt;
}
