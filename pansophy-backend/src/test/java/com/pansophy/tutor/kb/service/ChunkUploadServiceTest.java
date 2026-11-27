package com.pansophy.tutor.kb.service;

import com.baomidou.mybatisplus.core.MybatisConfiguration;
import com.baomidou.mybatisplus.core.metadata.TableInfoHelper;
import com.pansophy.tutor.admin.service.OperationLogWriter;
import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.course.entity.Course;
import com.pansophy.tutor.course.service.CourseService;
import com.pansophy.tutor.kb.dto.DocumentView;
import com.pansophy.tutor.kb.dto.UploadSessionCreateRequest;
import com.pansophy.tutor.kb.dto.UploadSessionView;
import com.pansophy.tutor.kb.entity.DocumentUploadChunk;
import com.pansophy.tutor.kb.entity.DocumentUploadSession;
import com.pansophy.tutor.kb.mapper.DocumentUploadChunkMapper;
import com.pansophy.tutor.kb.mapper.DocumentUploadSessionMapper;
import com.pansophy.tutor.kb.storage.StorageService;
import org.apache.ibatis.builder.MapperBuilderAssistant;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockMultipartFile;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class ChunkUploadServiceTest {

    private DocumentUploadSessionMapper sessionMapper;
    private DocumentUploadChunkMapper chunkMapper;
    private StorageService storageService;
    private CourseService courseService;
    private DocumentService documentService;
    private OperationLogWriter auditWriter;
    private UploadSessionFailureRecorder failureRecorder;
    private ChunkUploadService service;

    @BeforeEach
    void setUp() {
        registerTableInfo(DocumentUploadSession.class);
        registerTableInfo(DocumentUploadChunk.class);
        sessionMapper = mock(DocumentUploadSessionMapper.class);
        chunkMapper = mock(DocumentUploadChunkMapper.class);
        storageService = mock(StorageService.class);
        courseService = mock(CourseService.class);
        documentService = mock(DocumentService.class);
        auditWriter = mock(OperationLogWriter.class);
        failureRecorder = mock(UploadSessionFailureRecorder.class);
        service = new ChunkUploadService(
                sessionMapper, chunkMapper, storageService, courseService,
                documentService, auditWriter, failureRecorder);
    }

    private static void registerTableInfo(Class<?> entityType) {
        if (TableInfoHelper.getTableInfo(entityType) != null) {
            return;
        }
        TableInfoHelper.initTableInfo(new MapperBuilderAssistant(new MybatisConfiguration(), ""), entityType);
    }

    @Test
    void initComputesTotalChunksAndPersistsSession() {
        Course course = new Course();
        course.setId(1L);
        when(courseService.requireWritableCourse(1L)).thenReturn(course);
        when(courseService.requireChapterInCourse(1L, null)).thenReturn(null);

        UploadSessionView view = service.init(
                new UploadSessionCreateRequest("lecture.pdf", 12L * 1024 * 1024, 1L, null, 5 * 1024 * 1024),
                7L);

        assertEquals(3, view.totalChunks());
        assertEquals(0, view.uploadedChunks());
        assertEquals("UPLOADING", view.status());
        verify(sessionMapper).insert(any(DocumentUploadSession.class));
    }

    @Test
    void completeRejectsWhenChunksAreMissing() {
        DocumentUploadSession session = session(2, 10, 5);
        when(sessionMapper.selectById(1L)).thenReturn(session);
        when(chunkMapper.selectList(any())).thenReturn(List.of(chunk(0, 5)));

        BusinessException error = assertThrows(BusinessException.class,
                () -> service.complete(1L, 7L));

        assertEquals(409, error.getCode());
    }

    @Test
    void completeMergesChunksAndCreatesDocument() {
        DocumentUploadSession session = session(2, 10, 5);
        when(sessionMapper.selectById(1L)).thenReturn(session);
        when(chunkMapper.selectList(any())).thenReturn(
                List.of(chunk(0, 5), chunk(1, 5)), List.of());
        when(storageService.load("part-0")).thenReturn(new byte[]{1, 2, 3, 4, 5});
        when(storageService.load("part-1")).thenReturn(new byte[]{6, 7, 8, 9, 10});
        when(documentService.uploadMerged(any(), eq("lecture.pdf"), eq(1L), isNull(), eq(7L)))
                .thenReturn(new DocumentView(99L, 1L, null, "lecture", "lecture.pdf",
                        "PDF", 10L, 1, "READY", 2, 7L, null, null));

        UploadSessionView view = service.complete(1L, 7L);

        assertEquals("COMPLETED", view.status());
        assertEquals(99L, view.documentId());
        assertEquals(100, view.percent());
        verify(documentService).uploadMerged(any(), eq("lecture.pdf"), eq(1L), isNull(), eq(7L));
    }

    @Test
    void uploadChunkStoresPartAndUpdatesProgress() {
        DocumentUploadSession session = session(2, 10, 5);
        when(sessionMapper.selectById(1L)).thenReturn(session);
        when(chunkMapper.selectOne(any())).thenReturn(null);
        when(storageService.store(eq("chunk-0"), any())).thenReturn("part-0");
        when(chunkMapper.selectCount(any())).thenReturn(1L);
        when(chunkMapper.selectList(any())).thenReturn(List.of(chunk(0, 5)));

        UploadSessionView view = service.uploadChunk(1L, 0,
                new MockMultipartFile("file", "part-0", "application/octet-stream",
                        new byte[]{1, 2, 3, 4, 5}), 7L);

        assertEquals(1, view.uploadedChunks());
        assertEquals(50, view.percent());
        verify(storageService).store(eq("chunk-0"), any());
    }

    @Test
    void initSanitizesTraversalFileName() {
        when(courseService.requireWritableCourse(1L)).thenReturn(new Course());
        when(courseService.requireChapterInCourse(1L, null)).thenReturn(null);

        UploadSessionView view = service.init(
                new UploadSessionCreateRequest("../../etc/讲义.pdf", 6L * 1024 * 1024, 1L, null, 5 * 1024 * 1024),
                7L);

        assertEquals("讲义.pdf", view.fileName());
    }

    @Test
    void completeRejectsTamperedChunkAndMarksSessionFailed() {
        DocumentUploadSession session = session(2, 10, 5);
        when(sessionMapper.selectById(1L)).thenReturn(session);
        DocumentUploadChunk tampered = chunk(0, 5);
        tampered.setDigest("deadbeef");
        when(chunkMapper.selectList(any())).thenReturn(List.of(tampered, chunk(1, 5)));
        when(storageService.load("part-0")).thenReturn(new byte[]{1, 2, 3, 4, 5});

        BusinessException error = assertThrows(BusinessException.class,
                () -> service.complete(1L, 7L));

        assertEquals(409, error.getCode());
        verify(failureRecorder).markFailed(eq(session), any());
        verify(documentService, never()).uploadMerged(any(), any(), any(), any(), any());
    }

    @Test
    void completeMarksSessionFailedWhenMergedContentRejected() {
        DocumentUploadSession session = session(2, 10, 5);
        when(sessionMapper.selectById(1L)).thenReturn(session);
        when(chunkMapper.selectList(any())).thenReturn(List.of(chunk(0, 5), chunk(1, 5)));
        when(storageService.load("part-0")).thenReturn(new byte[]{1, 2, 3, 4, 5});
        when(storageService.load("part-1")).thenReturn(new byte[]{6, 7, 8, 9, 10});
        when(documentService.uploadMerged(any(), any(), any(), any(), any()))
                .thenThrow(new BusinessException(400, "文件内容与扩展名不符：缺少 PDF 文件头，请确认文件真实格式"));

        BusinessException error = assertThrows(BusinessException.class,
                () -> service.complete(1L, 7L));

        assertEquals(400, error.getCode());
        verify(failureRecorder).markFailed(eq(session), any());
    }

    @Test
    void rejectsSessionOwnedByAnotherUser() {
        DocumentUploadSession session = session(2, 10, 5);
        session.setCreatedBy(8L);
        when(sessionMapper.selectById(1L)).thenReturn(session);

        BusinessException error = assertThrows(BusinessException.class,
                () -> service.get(1L, 7L));

        assertEquals(403, error.getCode());
    }

    private DocumentUploadSession session(int totalChunks, long fileSize, int chunkSize) {
        DocumentUploadSession session = new DocumentUploadSession();
        session.setId(1L);
        session.setCourseId(1L);
        session.setFileName("lecture.pdf");
        session.setFileSize(fileSize);
        session.setFileType("PDF");
        session.setChunkSize(chunkSize);
        session.setTotalChunks(totalChunks);
        session.setUploadedChunks(0);
        session.setStatus("UPLOADING");
        session.setCreatedBy(7L);
        return session;
    }

    private DocumentUploadChunk chunk(int index, int size) {
        DocumentUploadChunk chunk = new DocumentUploadChunk();
        chunk.setSessionId(1L);
        chunk.setChunkIndex(index);
        chunk.setObjectKey("part-" + index);
        chunk.setSize(size);
        return chunk;
    }
}
