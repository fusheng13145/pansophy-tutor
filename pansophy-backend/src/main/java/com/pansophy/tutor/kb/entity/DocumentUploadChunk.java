package com.pansophy.tutor.kb.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.time.LocalDateTime;

/** 文档分片元数据：仅记录分片对象键与序号，文件块本体在 StorageService。 */
@Data
@TableName("document_upload_chunks")
public class DocumentUploadChunk {

    @TableId(type = IdType.AUTO)
    private Long id;

    @TableField("session_id")
    private Long sessionId;

    @TableField("chunk_index")
    private Integer chunkIndex;

    @TableField("object_key")
    private String objectKey;

    private Integer size;

    /** 分片内容的 SHA-256（上传时计算）；合并前复核，防止存储层篡改或对象错位。 */
    private String digest;

    @TableField("created_at")
    private LocalDateTime createdAt;
}
