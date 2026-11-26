package com.pansophy.tutor.kb.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.time.LocalDateTime;

/**
 * 文档版本历史：记录每次内容替换的文件引用、上传人与上传时间；主表 documents
 * 冗余当前激活版本的文件态，历史版本不参与检索，仅供回溯。
 */
@Data
@TableName("document_versions")
public class DocumentVersion {

    @TableId(type = IdType.AUTO)
    private Long id;

    @TableField("document_id")
    private Long documentId;

    private Integer version;

    @TableField("file_name")
    private String fileName;

    @TableField("object_key")
    private String objectKey;

    @TableField("file_type")
    private String fileType;

    @TableField("file_size")
    private Long fileSize;

    @TableField("uploader_id")
    private Long uploaderId;

    @TableField("is_active")
    private Integer isActive;

    @TableField("created_at")
    private LocalDateTime createdAt;
}
