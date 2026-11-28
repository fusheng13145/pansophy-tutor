package com.pansophy.tutor.kb.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.pansophy.tutor.admin.service.OperationLogWriter;
import com.pansophy.tutor.course.entity.Course;
import com.pansophy.tutor.engine.EngineClient;
import com.pansophy.tutor.engine.EngineEnvelope;
import com.pansophy.tutor.engine.EngineUnavailableException;
import com.pansophy.tutor.kb.entity.Document;
import com.pansophy.tutor.kb.entity.DocumentChunk;
import com.pansophy.tutor.kb.mapper.DocumentChunkMapper;
import com.pansophy.tutor.kb.mapper.DocumentMapper;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class DocumentIngestServiceTest {

    private final ObjectMapper mapper = new ObjectMapper();
    private EngineClient engineClient;
    private DocumentMapper documentMapper;
    private DocumentChunkMapper chunkMapper;
    private OperationLogWriter auditWriter;
    private DocumentIngestService service;

    @BeforeEach
    void setUp() {
        engineClient = mock(EngineClient.class);
        documentMapper = mock(DocumentMapper.class);
        chunkMapper = mock(DocumentChunkMapper.class);
        auditWriter = mock(OperationLogWriter.class);
        service = new DocumentIngestService(engineClient, documentMapper, chunkMapper, auditWriter);
    }

    private Document document() {
        Document document = new Document();
        document.setId(1L);
        document.setCourseId(1L);
        document.setChapterId(2L);
        document.setFileName("网络.pdf");
        document.setFileType("PDF");
        document.setStatus("PENDING");
        document.setChunkCount(0);
        return document;
    }

    private Course course() {
        Course course = new Course();
        course.setId(1L);
        course.setCode("CS101");
        return course;
    }

    private EngineEnvelope envelope(JsonNode data) {
        return new EngineEnvelope(0, "ok", "FULL", data, List.of());
    }

    @Test
    void ingestSuccessMarksReadyAndPersistsChunks() {
        JsonNode data = mapper.createObjectNode()
                .put("chunk_count", 2)
                .put("indexed", 2)
                .set("chunks", mapper.createArrayNode()
                        .add(mapper.createObjectNode().put("index", 0).put("section", "1.1")
                                .put("content", "TCP 提供可靠传输"))
                        .add(mapper.createObjectNode().put("index", 1).put("section", "")
                                .put("content", "UDP 无连接")));
        when(engineClient.postMultipart(anyString(), any(), anyString(), any())).thenReturn(envelope(data));

        Document document = document();
        service.ingest(document, course(), "正文".getBytes(StandardCharsets.UTF_8));

        assertEquals("READY", document.getStatus());
        assertEquals(2, document.getChunkCount());

        ArgumentCaptor<DocumentChunk> chunkCaptor = ArgumentCaptor.forClass(DocumentChunk.class);
        verify(chunkMapper, org.mockito.Mockito.times(2)).insert(chunkCaptor.capture());
        List<DocumentChunk> chunks = chunkCaptor.getAllValues();
        assertEquals(0, chunks.get(0).getChunkIndex());
        assertEquals("TCP 提供可靠传输", chunks.get(0).getContent());
        assertEquals("网络.pdf#1.1", chunks.get(0).getSourceRef());
        assertEquals(1, chunks.get(1).getChunkIndex());
        assertEquals("网络.pdf", chunks.get(1).getSourceRef());

        verify(documentMapper).updateById(document);
        verify(auditWriter).recordSuccess(anyString(), anyString(), anyString(), anyString(),
                anyString(), anyString());
    }

    @Test
    void ingestForwardsCourseRefAndOwnershipFields() {
        when(engineClient.postMultipart(anyString(), any(), anyString(), any()))
                .thenReturn(envelope(mapper.createObjectNode().put("chunk_count", 1)));

        service.ingest(document(), course(), "正文".getBytes(StandardCharsets.UTF_8));

        ArgumentCaptor<String> pathCaptor = ArgumentCaptor.forClass(String.class);
        ArgumentCaptor<String> nameCaptor = ArgumentCaptor.forClass(String.class);
        @SuppressWarnings("unchecked")
        ArgumentCaptor<Map<String, Object>> formCaptor = ArgumentCaptor.forClass(Map.class);
        verify(engineClient).postMultipart(pathCaptor.capture(), any(), nameCaptor.capture(),
                formCaptor.capture());

        assertEquals("/api/v1/ingest", pathCaptor.getValue());
        assertEquals("网络.pdf", nameCaptor.getValue());
        Map<String, Object> form = formCaptor.getValue();
        assertEquals("CS101", form.get("course_ref"));
        assertEquals(1L, form.get("course_id"));
        assertEquals("pdf", form.get("file_type"));
        assertEquals(2L, form.get("chapter_id"));
        assertEquals("chapter:2", form.get("chapter_ref"));
    }

    @Test
    void ingestIndexOnlyForwardsGraphFlag() {
        when(engineClient.postMultipart(anyString(), any(), anyString(), any()))
                .thenReturn(envelope(mapper.createObjectNode().put("chunk_count", 1)));

        service.ingest(document(), course(), "正文".getBytes(StandardCharsets.UTF_8), false);

        @SuppressWarnings("unchecked")
        ArgumentCaptor<Map<String, Object>> formCaptor = ArgumentCaptor.forClass(Map.class);
        verify(engineClient).postMultipart(anyString(), any(), anyString(), formCaptor.capture());
        assertEquals(Boolean.TRUE, formCaptor.getValue().get("index_only"));
    }

    @Test
    void deleteCascadePassesRawDocNameToHttpClient() {
        Document document = document();
        document.setFileName("计算机网络_第1章.txt");

        service.deleteCascade(document, course());

        ArgumentCaptor<String> pathCaptor = ArgumentCaptor.forClass(String.class);
        verify(engineClient).delete(pathCaptor.capture());
        assertTrue(pathCaptor.getValue().contains("doc_name=计算机网络_第1章.txt"));
        assertFalse(pathCaptor.getValue().contains("%"),
                "预编码会被 RestClient 二次编码，导致引擎收到字面 %E8 而无法匹配");
    }

    @Test
    void ingestFailureMarksFailedAndWritesAuditWithoutThrowing() {
        when(engineClient.postMultipart(anyString(), any(), anyString(), any()))
                .thenThrow(new EngineUnavailableException("引擎不可达"));

        Document document = document();
        service.ingest(document, course(), "正文".getBytes(StandardCharsets.UTF_8));

        assertEquals("FAILED", document.getStatus());
        assertEquals(0, document.getChunkCount());
        verify(documentMapper).updateById(document);
        verify(auditWriter).recordFailure(anyString(), anyString(), anyString(), anyString(),
                anyString(), anyString(), anyString());
        assertTrue(true);
    }
}
