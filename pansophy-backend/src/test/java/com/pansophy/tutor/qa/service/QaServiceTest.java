package com.pansophy.tutor.qa.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.pansophy.tutor.admin.entity.AiCallLog;
import com.pansophy.tutor.admin.mapper.AiCallLogMapper;
import com.pansophy.tutor.course.entity.Course;
import com.pansophy.tutor.course.service.CourseService;
import com.pansophy.tutor.engine.EngineClient;
import com.pansophy.tutor.engine.EngineEnvelope;
import com.pansophy.tutor.engine.EngineUnavailableException;
import com.pansophy.tutor.engine.SourceCitation;
import com.pansophy.tutor.qa.dto.QaAskRequest;
import com.pansophy.tutor.qa.dto.QaAskResponse;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class QaServiceTest {

    private final ObjectMapper mapper = new ObjectMapper();
    private CourseService courseService;
    private EngineClient engineClient;
    private AiCallLogMapper aiCallLogMapper;
    private QaService service;

    @BeforeEach
    void setUp() {
        courseService = mock(CourseService.class);
        engineClient = mock(EngineClient.class);
        aiCallLogMapper = mock(AiCallLogMapper.class);
        service = new QaService(courseService, engineClient, aiCallLogMapper);

        Course course = new Course();
        course.setId(1L);
        course.setCode("CS101");
        when(courseService.requireCourseEntity(1L)).thenReturn(course);
    }

    private EngineEnvelope envelope(JsonNode data) {
        return new EngineEnvelope(0, "ok", "FULL", data,
                List.of(new SourceCitation("教材.pdf", "5.9", null, "滑动窗口")));
    }

    private JsonNode qaData() {
        return mapper.createObjectNode()
                .put("answer", "TCP 通过确认重传保障可靠传输。")
                .put("provider", "ollama")
                .put("model", "deepseek-r1:8b")
                .put("used_llm", true)
                .put("graph_degraded", false)
                .set("hits", mapper.createArrayNode());
    }

    @Test
    void askForwardsCourseRefAndMapsResponseAndLogsSuccess() {
        when(engineClient.post(anyString(), any())).thenReturn(envelope(qaData()));

        QaAskRequest request = new QaAskRequest("TCP 如何保证可靠传输？", 1L, null, List.of());
        QaAskResponse response = service.ask(request);

        assertEquals("TCP 通过确认重传保障可靠传输。", response.answer());
        assertEquals("ollama", response.provider());
        assertEquals("deepseek-r1:8b", response.model());
        assertEquals(Boolean.TRUE, response.usedLlm());
        assertEquals(1, response.sources().size());
        assertEquals("教材.pdf", response.sources().get(0).doc());

        ArgumentCaptor<Object> bodyCaptor = ArgumentCaptor.forClass(Object.class);
        verify(engineClient).post(anyString(), bodyCaptor.capture());
        @SuppressWarnings("unchecked")
        Map<String, Object> payload = (Map<String, Object>) bodyCaptor.getValue();
        assertEquals("CS101", payload.get("course_ref"));
        assertEquals(1L, payload.get("course_id"));
        assertEquals("TCP 如何保证可靠传输？", payload.get("question"));

        ArgumentCaptor<AiCallLog> logCaptor = ArgumentCaptor.forClass(AiCallLog.class);
        verify(aiCallLogMapper).insert(logCaptor.capture());
        AiCallLog entry = logCaptor.getValue();
        assertEquals("QA_ASK", entry.getScene());
        assertEquals(1, entry.getSuccess());
        assertEquals("ollama", entry.getProvider());
        assertEquals(1L, entry.getCourseId());
    }

    @Test
    void askGeneralKnowledgeWithoutCourseSkipsCourseLookup() {
        when(engineClient.post(anyString(), any())).thenReturn(envelope(qaData()));

        QaAskRequest request = new QaAskRequest("什么是网络协议？", null, null, null);
        QaAskResponse response = service.ask(request);

        assertEquals("FULL", response.mode());
        ArgumentCaptor<Object> bodyCaptor = ArgumentCaptor.forClass(Object.class);
        verify(engineClient).post(anyString(), bodyCaptor.capture());
        @SuppressWarnings("unchecked")
        Map<String, Object> payload = (Map<String, Object>) bodyCaptor.getValue();
        assertNull(payload.get("course_ref"));
        assertNull(payload.get("course_id"));
    }

    @Test
    void askEngineUnavailableLogsFailureAndRethrows() {
        when(engineClient.post(anyString(), any()))
                .thenThrow(new EngineUnavailableException("AI 引擎不可达"));

        QaAskRequest request = new QaAskRequest("测试问题", 1L, null, null);
        assertThrows(EngineUnavailableException.class, () -> service.ask(request));

        ArgumentCaptor<AiCallLog> logCaptor = ArgumentCaptor.forClass(AiCallLog.class);
        verify(aiCallLogMapper).insert(logCaptor.capture());
        AiCallLog entry = logCaptor.getValue();
        assertEquals(0, entry.getSuccess());
        assertEquals("QA_ASK", entry.getScene());
    }
}
