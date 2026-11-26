package com.pansophy.tutor.kb.dto;

import com.pansophy.tutor.kb.entity.Document;

import java.time.LocalDateTime;

/** 文档元数据视图，供列表、详情与上传响应使用。 */
public record DocumentView(
        Long id,
        Long courseId,
        Long chapterId,
        String title,
        String fileName,
        String fileType,
        Long fileSize,
        Integer version,
        String status,
        Integer chunkCount,
        Long uploaderId,
        LocalDateTime createdAt,
        LocalDateTime updatedAt
) {

    public static DocumentView from(Document document) {
        return new DocumentView(
                document.getId(),
                document.getCourseId(),
                document.getChapterId(),
                document.getTitle(),
                document.getFileName(),
                document.getFileType(),
                document.getFileSize(),
                document.getVersion(),
                document.getStatus(),
                document.getChunkCount(),
                document.getUploaderId(),
                document.getCreatedAt(),
                document.getUpdatedAt()
        );
    }
}
