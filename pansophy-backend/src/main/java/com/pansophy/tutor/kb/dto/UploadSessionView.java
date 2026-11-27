package com.pansophy.tutor.kb.dto;

import com.pansophy.tutor.kb.entity.DocumentUploadSession;

import java.util.List;

/** 分片上传会话视图：进度、已上传分片与合并结果。 */
public record UploadSessionView(
        Long id,
        Long courseId,
        Long chapterId,
        String fileName,
        Long fileSize,
        String fileType,
        Integer chunkSize,
        Integer totalChunks,
        Integer uploadedChunks,
        List<Integer> uploadedIndexes,
        Integer percent,
        String status,
        Long documentId
) {

    public static UploadSessionView from(DocumentUploadSession session, List<Integer> indexes) {
        int total = session.getTotalChunks() == null ? 0 : session.getTotalChunks();
        int uploaded = indexes.size();
        int percent = "COMPLETED".equals(session.getStatus()) ? 100
                : total == 0 ? 0 : (int) Math.round(uploaded * 100.0 / total);
        return new UploadSessionView(
                session.getId(),
                session.getCourseId(),
                session.getChapterId(),
                session.getFileName(),
                session.getFileSize(),
                session.getFileType(),
                session.getChunkSize(),
                total,
                uploaded,
                indexes,
                percent,
                session.getStatus(),
                session.getDocumentId()
        );
    }
}
