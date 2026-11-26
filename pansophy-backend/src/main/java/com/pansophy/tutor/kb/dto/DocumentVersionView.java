package com.pansophy.tutor.kb.dto;

import com.pansophy.tutor.kb.entity.DocumentVersion;

import java.time.LocalDateTime;

/** 文档版本历史条目；对象存储内部键不对外回显。 */
public record DocumentVersionView(
        Long id,
        Long documentId,
        Integer version,
        String fileName,
        String fileType,
        Long fileSize,
        Long uploaderId,
        Boolean active,
        LocalDateTime createdAt
) {

    public static DocumentVersionView from(DocumentVersion version) {
        return new DocumentVersionView(
                version.getId(),
                version.getDocumentId(),
                version.getVersion(),
                version.getFileName(),
                version.getFileType(),
                version.getFileSize(),
                version.getUploaderId(),
                version.getIsActive() != null && version.getIsActive() == 1,
                version.getCreatedAt()
        );
    }
}
