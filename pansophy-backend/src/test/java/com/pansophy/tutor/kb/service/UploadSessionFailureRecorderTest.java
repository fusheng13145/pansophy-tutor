package com.pansophy.tutor.kb.service;

import com.pansophy.tutor.admin.service.OperationLogWriter;
import com.pansophy.tutor.kb.entity.DocumentUploadSession;
import com.pansophy.tutor.kb.mapper.DocumentUploadSessionMapper;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;

class UploadSessionFailureRecorderTest {

    @Test
    void markFailedUpdatesStatusAndWritesFailureAudit() {
        DocumentUploadSessionMapper sessionMapper = mock(DocumentUploadSessionMapper.class);
        OperationLogWriter auditWriter = mock(OperationLogWriter.class);
        UploadSessionFailureRecorder recorder = new UploadSessionFailureRecorder(sessionMapper, auditWriter);

        DocumentUploadSession session = new DocumentUploadSession();
        session.setId(9L);
        session.setFileName("lecture.pdf");

        recorder.markFailed(session, "分片 1 摘要不符，请重新上传");

        assertEquals("FAILED", session.getStatus());
        verify(sessionMapper).updateById(session);
        verify(auditWriter).recordFailure(eq("KB"), eq("IMPORT"), eq("DOCUMENT_UPLOAD"), eq("9"),
                any(), any(), eq("分片 1 摘要不符，请重新上传"));
    }
}
