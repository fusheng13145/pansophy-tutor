package com.pansophy.tutor.qa.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;
import com.pansophy.tutor.qa.dto.MessageView;
import com.pansophy.tutor.qa.dto.SessionDetailView;
import com.pansophy.tutor.qa.entity.ChatMessage;
import com.pansophy.tutor.qa.entity.ChatSession;
import com.pansophy.tutor.qa.mapper.ChatMessageMapper;
import com.pansophy.tutor.qa.mapper.ChatSessionMapper;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyBoolean;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class ChatSessionServiceTest {

    private static final Long USER_ID = 3L;

    private final ObjectMapper mapper = new ObjectMapper();
    private ChatSessionMapper sessionMapper;
    private ChatMessageMapper messageMapper;
    private ChatSessionService service;

    @BeforeEach
    void setUp() {
        sessionMapper = mock(ChatSessionMapper.class);
        messageMapper = mock(ChatMessageMapper.class);
        service = new ChatSessionService(sessionMapper, messageMapper);
    }

    private ChatSession ownedSession(Long courseId) {
        ChatSession session = new ChatSession();
        session.setId(1L);
        session.setSessionUid("sid-1");
        session.setUserId(USER_ID);
        session.setCourseId(courseId);
        session.setTitle("新对话");
        session.setMessageCount(0);
        session.setDeleted(0);
        return session;
    }

    @Test
    void createSessionAppliesDefaults() {
        ChatSession session = service.createSession(USER_ID, 1L);

        assertNotNull(session.getSessionUid());
        assertEquals("新对话", session.getTitle());
        assertEquals(0, session.getMessageCount());
        assertEquals(0, session.getDeleted());
        assertEquals(1L, session.getCourseId());

        ArgumentCaptor<ChatSession> captor = ArgumentCaptor.forClass(ChatSession.class);
        verify(sessionMapper).insert(captor.capture());
        assertEquals(USER_ID, captor.getValue().getUserId());
    }

    @Test
    void firstUserMessageBecomesTruncatedTitle() {
        ChatSession session = ownedSession(1L);
        when(sessionMapper.selectOne(any(), anyBoolean())).thenReturn(session);

        String longQuestion = "网络协议分层模型到底是如何定义各层职责与交互边界的呢";
        service.appendMessage("sid-1", "user", longQuestion, null, null);

        ArgumentCaptor<ChatSession> sessionCaptor = ArgumentCaptor.forClass(ChatSession.class);
        verify(sessionMapper).updateById(sessionCaptor.capture());
        ChatSession updated = sessionCaptor.getValue();
        assertEquals(1, updated.getMessageCount());
        assertEquals(20, updated.getTitle().length() - 1); // 20 字 + 省略号
        assertEquals("…", updated.getTitle().substring(20));
    }

    @Test
    void missingSessionThrowsNotFound() {
        when(sessionMapper.selectOne(any(), anyBoolean())).thenReturn(null);

        BusinessException ex = assertThrows(BusinessException.class,
                () -> service.requireOwnedSession("sid-1", USER_ID));
        assertEquals(ErrorCode.NOT_FOUND, ex.getCode());
    }

    @Test
    void otherUserSessionThrowsForbidden() {
        ChatSession session = ownedSession(1L);
        session.setUserId(9L);
        when(sessionMapper.selectOne(any(), anyBoolean())).thenReturn(session);

        BusinessException ex = assertThrows(BusinessException.class,
                () -> service.requireOwnedSession("sid-1", USER_ID));
        assertEquals(ErrorCode.FORBIDDEN, ex.getCode());
    }

    @Test
    void getDetailParsesStoredSources() throws Exception {
        ChatSession session = ownedSession(1L);
        when(sessionMapper.selectOne(any(), anyBoolean())).thenReturn(session);

        String sourcesJson = mapper.writeValueAsString(
                List.of(new com.pansophy.tutor.engine.SourceCitation("教材.pdf", "5.9", null, "滑动窗口")));
        ChatMessage assistant = new ChatMessage();
        assistant.setRole("assistant");
        assistant.setContent("答案正文");
        assistant.setSources(sourcesJson);
        when(messageMapper.selectList(any())).thenReturn(List.of(assistant));

        SessionDetailView detail = service.getDetail("sid-1", USER_ID);

        assertEquals("sid-1", detail.sessionId());
        List<MessageView> messages = detail.messages();
        assertEquals(1, messages.size());
        assertEquals("教材.pdf", messages.get(0).sources().get(0).doc());
        assertEquals("5.9", messages.get(0).sources().get(0).section());
    }
}
