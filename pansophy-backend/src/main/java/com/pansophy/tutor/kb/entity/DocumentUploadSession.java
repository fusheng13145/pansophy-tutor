package com.pansophy.tutor.kb.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.time.LocalDateTime;

/** 文档分片上传会话：保存断点续传所需的文件元数据与进度。 */
@Data
@TableName("document_upload_sessions")
public class DocumentUploadSession {

    @TableId(type = IdType.AUTO)
    private Long id;

    @TableField("course_id")
    private Long courseId;

    @TableField("chapter_id")
    private Long chapterId;

    @TableField("file_name")
    private String fileName;

    @TableField("file_size")
    private Long fileSize;

    @TableField("file_type")
    private String fileType;

    @TableField("chunk_size")
    private Integer chunkSize;

    @TableField("total_chunks")
    private Integer totalChunks;

    @TableField("uploaded_chunks")
    private Integer uploadedChunks;

    /** UPLOADING / COMPLETED / ABORTED / FAILED。 */
    private String status;

    @TableField("object_key")
    private String objectKey;

    /** 合并后文件的 SHA-256，作为"这次上传最终交付了什么"的完整性凭据。 */
    @TableField("merged_digest")
    private String mergedDigest;

    @TableField("document_id")
    private Long documentId;

    @TableField("created_by")
    private Long createdBy;

    @TableField("created_at")
    private LocalDateTime createdAt;

    @TableField("updated_at")
    private LocalDateTime updatedAt;
}
