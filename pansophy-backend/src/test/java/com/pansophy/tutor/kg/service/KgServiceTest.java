package com.pansophy.tutor.kg.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.pansophy.tutor.admin.service.OperationLogWriter;
import com.pansophy.tutor.course.entity.Course;
import com.pansophy.tutor.course.service.CourseService;
import com.pansophy.tutor.engine.EngineClient;
import com.pansophy.tutor.engine.EngineEnvelope;
import com.pansophy.tutor.kg.dto.KgNodeCreateRequest;
import com.pansophy.tutor.kg.dto.KgRelationRequest;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class KgServiceTest {

    private final ObjectMapper mapper = new ObjectMapper();
    private CourseService courseService;
    private EngineClient engineClient;
    private OperationLogWriter auditWriter;
    private KgService service;

    @BeforeEach
    void setUp() {
        courseService = mock(CourseService.class);
        engineClient = mock(EngineClient.class);
        auditWriter = mock(OperationLogWriter.class);
        service = new KgService(courseService, engineClient, auditWriter);

        Course course = new Course();
        course.setId(1L);
        course.setCode("CS101");
        when(courseService.requireCourseEntity(1L)).thenReturn(course);
        when(courseService.requireWritableCourse(1L)).thenReturn(course);
    }

    private EngineEnvelope envelope(JsonNode data) {
        return new EngineEnvelope(0, "ok", "FULL", data, List.of());
    }

    @Test
    void listNodesForwardsCourseRefAndReturnsEngineData() {
        JsonNode data = mapper.createObjectNode().put("count", 1);
        when(engineClient.get(anyString())).thenReturn(envelope(data));

        JsonNode result = service.listNodes(1L, "APPROVED");

        assertSame(data, result);
        ArgumentCaptor<String> path = ArgumentCaptor.forClass(String.class);
        verify(engineClient).get(path.capture());
        String url = path.getValue();
        assert url.contains("/api/v1/kg/nodes");
        assert url.contains("course_ref=CS101");
        assert url.contains("status=APPROVED");
    }

    @Test
    void createNodeMapsBodyAndWritesAudit() {
        JsonNode data = mapper.createObjectNode().put("name", "UDP协议");
        when(engineClient.post(anyString(), org.mockito.ArgumentMatchers.any())).thenReturn(envelope(data));

        KgNodeCreateRequest request = new KgNodeCreateRequest(
                "UDP协议", "无连接传输", "CONCEPT", List.of("用户数据报协议"),
                "传输层", "ch-5");

        JsonNode result = service.createNode(1L, request);

        assertSame(data, result);
        ArgumentCaptor<String> path = ArgumentCaptor.forClass(String.class);
        @SuppressWarnings("unchecked")
        ArgumentCaptor<Object> body = ArgumentCaptor.forClass(Object.class);
        verify(engineClient).post(path.capture(), body.capture());
        String url = path.getValue();
        assert url.contains("/api/v1/kg/nodes");
        assert url.contains("course_ref=CS101");

        @SuppressWarnings("unchecked")
        Map<String, Object> payload = (Map<String, Object>) body.getValue();
        assertEquals("UDP协议", payload.get("name"));
        assertEquals("无连接传输", payload.get("definition"));
        assertEquals("CONCEPT", payload.get("type"));
        assertEquals("ch-5", payload.get("chapter_ref"));
        verify(auditWriter).recordSuccess(org.mockito.ArgumentMatchers.eq("KG"),
                org.mockito.ArgumentMatchers.eq("CREATE"), org.mockito.ArgumentMatchers.eq("NODE"),
                org.mockito.ArgumentMatchers.eq("UDP协议"), anyString(), anyString());
    }

    @Test
    void createRelationMapsRawLabelAndConfidence() {
        when(engineClient.post(anyString(), org.mockito.ArgumentMatchers.any()))
                .thenReturn(envelope(mapper.createObjectNode()));

        KgRelationRequest request = new KgRelationRequest(
                "传输层", "UDP协议", "RELATED", "相关", 0.75);

        service.createRelation(1L, request);

        @SuppressWarnings("unchecked")
        ArgumentCaptor<Object> body = ArgumentCaptor.forClass(Object.class);
        verify(engineClient).post(anyString(), body.capture());
        @SuppressWarnings("unchecked")
        Map<String, Object> payload = (Map<String, Object>) body.getValue();
        assertEquals("传输层", payload.get("source"));
        assertEquals("UDP协议", payload.get("target"));
        assertEquals("相关", payload.get("raw_label"));
        assertEquals(0.75, payload.get("confidence"));
    }

    @Test
    void deleteRelationPassesSourceAndTargetAsQuery() {
        when(engineClient.delete(anyString()))
                .thenReturn(envelope(mapper.createObjectNode().put("removed", true)));

        service.deleteRelation(1L, "传输层", "UDP协议");

        ArgumentCaptor<String> path = ArgumentCaptor.forClass(String.class);
        verify(engineClient).delete(path.capture());
        String url = path.getValue();
        assert url.contains("/api/v1/kg/relations");
        assert url.contains("source=传输层");
        assert url.contains("target=UDP协议");
        verify(auditWriter).recordSuccess(org.mockito.ArgumentMatchers.eq("KG"),
                org.mockito.ArgumentMatchers.eq("DELETE"), org.mockito.ArgumentMatchers.eq("RELATION"),
                anyString(), anyString(), anyString());
    }

    @Test
    void deleteRelationMissingTargetThrowsNotFound() {
        when(engineClient.delete(anyString()))
                .thenReturn(envelope(mapper.createObjectNode().put("removed", false)));

        com.pansophy.tutor.common.exception.BusinessException ex =
                org.junit.jupiter.api.Assertions.assertThrows(
                        com.pansophy.tutor.common.exception.BusinessException.class,
                        () -> service.deleteRelation(1L, "传输层", "UDP协议"));
        assertEquals(com.pansophy.tutor.common.exception.ErrorCode.NOT_FOUND, ex.getCode());
    }

    @Test
    void nodesByDocumentFiltersProvenanceDoc() {
        JsonNode nodes = mapper.createObjectNode().set("nodes", mapper.createArrayNode()
                .add(mapper.createObjectNode().put("name", "UDP协议")
                        .set("provenance", mapper.createObjectNode().put("doc", "lecture1.txt")))
                .add(mapper.createObjectNode().put("name", "TCP协议")
                        .set("provenance", mapper.createObjectNode().put("doc", "lecture2.txt")))
                .add(mapper.createObjectNode().put("name", "无来源节点")));
        when(engineClient.get(anyString())).thenReturn(envelope(nodes));

        JsonNode result = service.nodesByDocument(1L, "lecture1.txt");

        assertEquals(1, result.size());
        assertEquals("UDP协议", result.get(0).path("name").asText());
        ArgumentCaptor<String> path = ArgumentCaptor.forClass(String.class);
        verify(engineClient).get(path.capture());
        assert path.getValue().contains("course_ref=CS101");
        assert !path.getValue().contains("status=");
    }

    @Test
    void subgraphForwardsModeChapterPageAndClampsPageSize() {
        JsonNode data = mapper.createObjectNode().put("mode", "browse");
        when(engineClient.get(anyString())).thenReturn(envelope(data));

        JsonNode result = service.subgraph(1L, "browse", "4", 2, 999, "IP");

        assertSame(data, result);
        ArgumentCaptor<String> path = ArgumentCaptor.forClass(String.class);
        verify(engineClient).get(path.capture());
        String url = path.getValue();
        assert url.contains("/api/v1/kg/subgraph");
        assert url.contains("course_ref=CS101");
        assert url.contains("mode=browse");
        assert url.contains("chapter=4");
        assert url.contains("page=2");
        assert url.contains("page_size=200");
        assert url.contains("anchor=IP");
    }

    @Test
    void subgraphRejectsUnknownMode() {
        com.pansophy.tutor.common.exception.BusinessException ex =
                org.junit.jupiter.api.Assertions.assertThrows(
                        com.pansophy.tutor.common.exception.BusinessException.class,
                        () -> service.subgraph(1L, "full", null, 1, 80, null));
        assertEquals(com.pansophy.tutor.common.exception.ErrorCode.BAD_REQUEST, ex.getCode());
    }

    @Test
    void catalogForwardsChapterAndMaxSamples() {
        JsonNode data = mapper.createObjectNode().put("totalNodes", 421);
        when(engineClient.get(anyString())).thenReturn(envelope(data));

        JsonNode result = service.catalog(1L, "4", 4);

        assertSame(data, result);
        ArgumentCaptor<String> path = ArgumentCaptor.forClass(String.class);
        verify(engineClient).get(path.capture());
        String url = path.getValue();
        assert url.contains("/api/v1/kg/catalog");
        assert url.contains("course_ref=CS101");
        assert url.contains("chapter=4");
        assert url.contains("max_samples=4");
    }
}