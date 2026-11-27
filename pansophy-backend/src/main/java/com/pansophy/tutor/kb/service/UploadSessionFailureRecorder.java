package com.pansophy.tutor.kb.service;

import com.pansophy.tutor.admin.service.OperationLogWriter;
import com.pansophy.tutor.kb.entity.DocumentUploadSession;
import com.pansophy.tutor.kb.mapper.DocumentUploadSessionMapper;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;

/**
 * 把分片会话置为 {@code FAILED} 并留失败审计（T6.20）。
 *
 * <p>必须独立事务：调用方 {@code ChunkUploadService.complete} 在自身事务内抛异常回滚，
 * 若在同一事务里写 FAILED，状态会随回滚一起消失，用户重查会话仍是 {@code UPLOADING}。</p>
 */
@Service
public class UploadSessionFailureRecorder {

    private final DocumentUploadSessionMapper sessionMapper;
    private final OperationLogWriter auditWriter;

    public UploadSessionFailureRecorder(DocumentUploadSessionMapper sessionMapper,
                                        OperationLogWriter auditWriter) {
        this.sessionMapper = sessionMapper;
        this.auditWriter = auditWriter;
    }

    @Transactional(propagation = Propagation.REQUIRES_NEW, rollbackFor = Exception.class)
    public void markFailed(DocumentUploadSession session, String reason) {
        session.setStatus("FAILED");
        sessionMapper.updateById(session);
        auditWriter.recordFailure("KB", "IMPORT", "DOCUMENT_UPLOAD", String.valueOf(session.getId()),
                "POST /api/v1/documents/uploads/" + session.getId() + "/complete",
                "分片合并校验失败：" + session.getFileName(), reason);
    }
}
