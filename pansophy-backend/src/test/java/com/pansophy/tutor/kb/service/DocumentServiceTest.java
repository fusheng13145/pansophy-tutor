package com.pansophy.tutor.kb.service;

import com.pansophy.tutor.admin.service.OperationLogWriter;
import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;
import com.pansophy.tutor.course.entity.Course;
import com.pansophy.tutor.course.service.CourseService;
import com.pansophy.tutor.kb.dto.DocumentVersionView;
import com.pansophy.tutor.kb.dto.DocumentView;
import com.pansophy.tutor.kb.entity.Document;
import com.pansophy.tutor.kb.entity.DocumentVersion;
import com.pansophy.tutor.kb.mapper.DocumentChunkMapper;
import com.pansophy.tutor.kb.mapper.DocumentMapper;
import com.pansophy.tutor.kb.mapper.DocumentVersionMapper;
import com.pansophy.tutor.kb.storage.StorageService;
import com.pansophy.tutor.security.CurrentUser;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.multipart.MultipartFile;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class DocumentServiceTest {

    private DocumentMapper documentMapper;
    private DocumentChunkMapper chunkMapper;
    private DocumentVersionMapper versionMapper;
    private StorageService storageService;
    private CourseService courseService;
    private OperationLogWriter auditWriter;
    private DocumentIngestService ingestService;
    private DocumentService service;

    @BeforeEach
    void setUp() {
        documentMapper = mock(DocumentMapper.class);
        chunkMapper = mock(DocumentChunkMapper.class);
        versionMapper = mock(DocumentVersionMapper.class);
        storageService = mock(StorageService.class);
        courseService = mock(CourseService.class);
        auditWriter = mock(OperationLogWriter.class);
        ingestService = mock(DocumentIngestService.class);
        service = new DocumentService(documentMapper, chunkMapper, versionMapper,
                storageService, courseService, auditWriter, ingestService);

        Course course = new Course();
        course.setId(1L);
        course.setCode("CS101");
        when(courseService.requireWritableCourse(1L)).thenReturn(course);
        when(courseService.requireChapterInCourse(any(), any())).thenReturn(null);
        authenticate(3L, "TEACHER");
    }

    @AfterEach
    void tearDown() {
        SecurityContextHolder.clearContext();
    }

    private void authenticate(Long userId, String role) {
        CurrentUser user = new CurrentUser(userId, "user-" + userId, role);
        var authentication = new UsernamePasswordAuthenticationToken(
                user, null, List.of(new SimpleGrantedAuthority("ROLE_" + role)));
        SecurityContextHolder.getContext().setAuthentication(authentication);
    }

    private MultipartFile pdfFile(String name) {
        return new MockMultipartFile("file", name, "application/pdf", "content".getBytes());
    }

    @Test
    void uploadPersistsDocumentAndFirstVersion() {
        when(storageService.store(any(), any())).thenReturn("key-1");

        DocumentView view = service.upload(pdfFile("网络.pdf"), 1L, null, 3L);

        assertEquals(1, view.version());
        assertEquals("PENDING", view.status());
        verify(documentMapper).insert(any(Document.class));
        verify(versionMapper).insert(any(DocumentVersion.class));
        verify(ingestService).ingest(any(Document.class), any(Course.class), any());
        verify(auditWriter).recordSuccess(any(), any(), any(), any(), any(), any());
    }

    @Test
    void replaceContentIncrementsVersionAndArchivesHistory() {
        Document document = new Document();
        document.setId(1L);
        document.setCourseId(1L);
        document.setVersion(1);
        document.setFileName("网络.pdf");
        document.setObjectKey("old-key");
        when(documentMapper.selectById(1L)).thenReturn(document);
        when(versionMapper.selectList(any())).thenReturn(List.of());
        when(storageService.store(any(), any())).thenReturn("key-2");

        DocumentView view = service.replaceContent(1L, pdfFile("网络v2.pdf"), 3L);

        assertEquals(2, view.version());
        assertEquals("PENDING", view.status());
        verify(versionMapper).update(any(DocumentVersion.class), any());
        verify(versionMapper).insert(any(DocumentVersion.class));
        verify(documentMapper).updateById(any(Document.class));
        verify(chunkMapper).delete(any());
        verify(ingestService).ingest(any(Document.class), any(Course.class), any());
    }

    @Test
    void uploadRejectsWhenCourseNotWritable() {
        when(courseService.requireWritableCourse(9L))
                .thenThrow(new BusinessException(ErrorCode.FORBIDDEN, "无权维护该课程"));

        BusinessException ex = assertThrows(BusinessException.class,
                () -> service.upload(pdfFile("网络.pdf"), 9L, null, 3L));
        assertEquals(ErrorCode.FORBIDDEN, ex.getCode());
    }

    @Test
    void versionHistoryMapsViewsDescending() {
        DocumentVersion v2 = new DocumentVersion();
        v2.setId(2L);
        v2.setDocumentId(1L);
        v2.setVersion(2);
        v2.setFileName("网络v2.pdf");
        v2.setIsActive(1);
        DocumentVersion v1 = new DocumentVersion();
        v1.setId(1L);
        v1.setDocumentId(1L);
        v1.setVersion(1);
        v1.setFileName("网络.pdf");
        v1.setIsActive(0);
        when(documentMapper.selectById(1L)).thenReturn(new Document());
        when(versionMapper.selectList(any())).thenReturn(List.of(v2, v1));

        List<DocumentVersionView> history = service.versionHistory(1L);

        assertEquals(2, history.size());
        assertEquals(2, history.get(0).version());
        assertTrue(history.get(0).active());
        assertEquals(1, history.get(1).version());
        assertTrue(history.get(1).active() == false);
    }
}
