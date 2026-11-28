package com.pansophy.tutor.qa.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.pansophy.tutor.admin.entity.AiCallLog;
import com.pansophy.tutor.admin.mapper.AiCallLogMapper;
import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.course.entity.Course;
import com.pansophy.tutor.course.service.CourseService;
import com.pansophy.tutor.engine.EngineClient;
import com.pansophy.tutor.engine.EngineEnvelope;
import com.pansophy.tutor.engine.EngineUnavailableException;
import com.pansophy.tutor.engine.SourceCitation;
import com.pansophy.tutor.qa.dto.QaAskRequest;
import com.pansophy.tutor.qa.dto.QaAskResponse;
import com.pansophy.tutor.qa.entity.ChatMessage;
import com.pansophy.tutor.qa.entity.ChatSession;
import com.pansophy.tutor.security.CurrentUser;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;

import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class QaServiceTest {

    private static final Long USER_ID = 3L;

    private final ObjectMapper mapper = new ObjectMapper();
    private CourseService courseService;
    private EngineClient engineClient;
    private AiCallLogMapper aiCallLogMapper;
    private ChatSessionService sessionService;
    private QaService service;

    @BeforeEach
    void setUp() {
        courseService = mock(CourseService.class);
        engineClient = mock(EngineClient.class);
        aiCallLogMapper = mock(AiCallLogMapper.class);
        sessionService = mock(ChatSessionService.class);
        service = new QaService(courseService, engineClient, aiCallLogMapper, sessionService);

        CurrentUser user = new CurrentUser(USER_ID, "student", "STUDENT");
        SecurityContextHolder.getContext().setAuthentication(
                new UsernamePasswordAuthenticationToken(
                        user, null, List.of(new SimpleGrantedAuthority("ROLE_STUDENT"))));

        Course course = new Course();
        course.setId(1L);
        course.setCode("CS101");
        when(courseService.requireCourseEntity(1L)).thenReturn(course);
    }

    @AfterEach
    void tearDown() {
        SecurityContextHolder.clearContext();
    }

    private ChatSession session(String uid, Long courseId) {
        ChatSession session = new ChatSession();
        session.setSessionUid(uid);
        session.setUserId(USER_ID);
        session.setCourseId(courseId);
        session.setMessageCount(0);
        return session;
    }

    private ChatMessage message(String role, String content) {
        ChatMessage message = new ChatMessage();
        message.setRole(role);
        message.setContent(content);
        return message;
    }

    private EngineEnvelope envelope(JsonNode data) {
        return new EngineEnvelope(0, "ok", "FULL", data,
                List.of(new SourceCitation("教材.pdf", "5.9", null, "滑动窗口")));
    }

    private JsonNode qaData() {
        return mapper.createObjectNode()
                .put("answer", "TCP 通过确认重传保障可靠传输。")
                .put("provider", "deepseek")
                .put("model", "deepseek-chat")
                .put("used_llm", true)
                .put("graph_degraded", false)
                .set("hits", mapper.createArrayNode());
    }

    @Test
    void askCreatesSessionPersistsBothTurnsAndLogsAsk() {
        when(sessionService.createSession(USER_ID, 1L)).thenReturn(session("new-uid", 1L));
        when(sessionService.listMessages("new-uid")).thenReturn(List.of());
        when(engineClient.post(anyString(), any())).thenReturn(envelope(qaData()));

        QaAskRequest request = new QaAskRequest("TCP 如何保证可靠传输？", 1L, null, null);
        QaAskResponse response = service.ask(request);

        assertEquals("new-uid", response.sessionId());
        assertEquals("TCP 通过确认重传保障可靠传输。", response.answer());

        verify(sessionService).appendMessage(eq("new-uid"), eq("user"),
                eq("TCP 如何保证可靠传输？"), eq(null), eq(null));
        verify(sessionService).appendMessage(eq("new-uid"), eq("assistant"),
                eq("TCP 通过确认重传保障可靠传输。"), any(), eq("deepseek-chat"));

        ArgumentCaptor<AiCallLog> logCaptor = ArgumentCaptor.forClass(AiCallLog.class);
        verify(aiCallLogMapper).insert(logCaptor.capture());
        AiCallLog entry = logCaptor.getValue();
        assertEquals("QA_ASK", entry.getScene());
        assertEquals(1, entry.getSuccess());
        assertEquals("new-uid", entry.getSessionUid());
        assertEquals(1L, entry.getCourseId());
    }

    @Test
    void askContinuesSessionReplaysHistoryAndLogsContinue() {
        ChatSession owned = session("sid-1", 1L);
        when(sessionService.requireOwnedSession("sid-1", USER_ID)).thenReturn(owned);
        when(sessionService.listMessages("sid-1")).thenReturn(List.of(
                message("user", "上一轮问题"), message("assistant", "上一轮回答")));
        when(engineClient.post(anyString(), any())).thenReturn(envelope(qaData()));

        QaAskRequest request = new QaAskRequest("那 TCP 呢？", 1L, null, "sid-1");
        QaAskResponse response = service.ask(request);

        assertEquals("sid-1", response.sessionId());

        ArgumentCaptor<Object> bodyCaptor = ArgumentCaptor.forClass(Object.class);
        verify(engineClient).post(anyString(), bodyCaptor.capture());
        @SuppressWarnings("unchecked")
        Map<String, Object> payload = (Map<String, Object>) bodyCaptor.getValue();
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> history = (List<Map<String, Object>>) payload.get("history");
        assertEquals(2, history.size());
        assertEquals("user", history.get(0).get("role"));
        assertEquals("上一轮问题", history.get(0).get("content"));
        assertEquals("hybrid", payload.get("mode"));

        ArgumentCaptor<AiCallLog> logCaptor = ArgumentCaptor.forClass(AiCallLog.class);
        verify(aiCallLogMapper).insert(logCaptor.capture());
        assertEquals("QA_CONTINUE", logCaptor.getValue().getScene());
    }

    @Test
    void askRejectsCourseMismatch() {
        when(sessionService.requireOwnedSession("sid-1", USER_ID))
                .thenReturn(session("sid-1", 1L));

        QaAskRequest request = new QaAskRequest("跨课程提问？", 2L, null, "sid-1");
        BusinessException ex = assertThrows(BusinessException.class, () -> service.ask(request));
        assertEquals("会话所属课程与本次请求不一致", ex.getMessage());
        verify(engineClient, never()).post(anyString(), any());
    }

    @Test
    void askRejectsGeneralSessionWithCourse() {
        when(sessionService.requireOwnedSession("sid-1", USER_ID))
                .thenReturn(session("sid-1", null));

        QaAskRequest request = new QaAskRequest("通识会话带课程？", 1L, null, "sid-1");
        BusinessException ex = assertThrows(BusinessException.class, () -> service.ask(request));
        assertEquals("通识会话不能指定课程", ex.getMessage());
        verify(engineClient, never()).post(anyString(), any());
    }

    @Test
    void askEngineUnavailableKeepsUserTurnAndLogsFailure() {
        when(sessionService.createSession(USER_ID, null)).thenReturn(session("new-uid", null));
        when(sessionService.listMessages("new-uid")).thenReturn(List.of());
        when(engineClient.post(anyString(), any()))
                .thenThrow(new EngineUnavailableException("AI 引擎不可达"));

        QaAskRequest request = new QaAskRequest("测试问题", null, null, null);
        assertThrows(EngineUnavailableException.class, () -> service.ask(request));

        // 用户提问已落库，但失败不写 assistant 消息。
        verify(sessionService).appendMessage(eq("new-uid"), eq("user"),
                eq("测试问题"), eq(null), eq(null));
        verify(sessionService, never()).appendMessage(eq("new-uid"), eq("assistant"),
                anyString(), any(), any());

        ArgumentCaptor<AiCallLog> logCaptor = ArgumentCaptor.forClass(AiCallLog.class);
        verify(aiCallLogMapper).insert(logCaptor.capture());
        AiCallLog entry = logCaptor.getValue();
        assertEquals(0, entry.getSuccess());
        assertEquals("QA_ASK", entry.getScene());
        assertNull(entry.getProvider());
    }
}
