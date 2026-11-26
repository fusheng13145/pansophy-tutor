package com.pansophy.tutor.qa.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;
import com.pansophy.tutor.engine.SourceCitation;
import com.pansophy.tutor.qa.dto.MessageView;
import com.pansophy.tutor.qa.dto.SessionDetailView;
import com.pansophy.tutor.qa.dto.SessionView;
import com.pansophy.tutor.qa.entity.ChatMessage;
import com.pansophy.tutor.qa.entity.ChatSession;
import com.pansophy.tutor.qa.mapper.ChatMessageMapper;
import com.pansophy.tutor.qa.mapper.ChatSessionMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

/**
 * 问答会话与历史记录服务（QA-1 / QA-7）：会话归属登录用户，消息按时间升序留存。
 * 历史回灌模型时的条数限量在编排层裁剪；本服务提供全量消息供历史详情展示。
 */
@Service
public class ChatSessionService {

    private static final String DEFAULT_TITLE = "新对话";
    private static final int TITLE_MAX_LENGTH = 20;
    private static final int LAST_MESSAGE_LENGTH = 100;

    private static final Logger log = LoggerFactory.getLogger(ChatSessionService.class);
    private static final ObjectMapper OBJECT_MAPPER = new ObjectMapper();
    private static final TypeReference<List<SourceCitation>> SOURCES_TYPE =
            new TypeReference<List<SourceCitation>>() {
            };

    private final ChatSessionMapper sessionMapper;
    private final ChatMessageMapper messageMapper;

    public ChatSessionService(ChatSessionMapper sessionMapper,
                              ChatMessageMapper messageMapper) {
        this.sessionMapper = sessionMapper;
        this.messageMapper = messageMapper;
    }

    /** 新建会话：通识会话 courseId 为空。 */
    @Transactional(rollbackFor = Exception.class)
    public ChatSession createSession(Long userId, Long courseId) {
        LocalDateTime now = LocalDateTime.now();
        ChatSession session = new ChatSession();
        session.setSessionUid(UUID.randomUUID().toString());
        session.setUserId(userId);
        session.setCourseId(courseId);
        session.setTitle(DEFAULT_TITLE);
        session.setMessageCount(0);
        session.setDeleted(0);
        session.setCreatedAt(now);
        session.setUpdatedAt(now);
        sessionMapper.insert(session);
        return session;
    }

    /**
     * 按业务 ID 取会话并校验归属：不存在或已删抛 404；非归属人抛 403。
     */
    public ChatSession requireOwnedSession(String sessionUid, Long userId) {
        ChatSession session = findByUid(sessionUid);
        if (session == null) {
            throw new BusinessException(ErrorCode.NOT_FOUND, "会话不存在或已删除");
        }
        if (userId == null || !userId.equals(session.getUserId())) {
            throw new BusinessException(ErrorCode.FORBIDDEN, "无权访问他人的 AI 会话");
        }
        return session;
    }

    /** 当前用户的会话列表，按最近更新倒序。 */
    public List<ChatSession> listSessions(Long userId) {
        if (userId == null) {
            return List.of();
        }
        LambdaQueryWrapper<ChatSession> wrapper = new LambdaQueryWrapper<ChatSession>()
                .eq(ChatSession::getUserId, userId)
                .eq(ChatSession::getDeleted, 0)
                .orderByDesc(ChatSession::getUpdatedAt, ChatSession::getId);
        return sessionMapper.selectList(wrapper);
    }

    /** 会话消息，按创建时间升序。 */
    public List<ChatMessage> listMessages(String sessionUid) {
        if (sessionUid == null) {
            return List.of();
        }
        LambdaQueryWrapper<ChatMessage> wrapper = new LambdaQueryWrapper<ChatMessage>()
                .eq(ChatMessage::getSessionUid, sessionUid)
                .eq(ChatMessage::getDeleted, 0)
                .orderByAsc(ChatMessage::getCreatedAt, ChatMessage::getId);
        return messageMapper.selectList(wrapper);
    }

    /**
     * 追加一条消息并维护会话计数；首条用户提问截取为会话标题。
     *
     * @param sourcesJson 溯源来源 JSON（仅 assistant 消息，可为 null）
     * @param model       生成模型标识（仅 assistant 消息，可为 null）
     */
    @Transactional(rollbackFor = Exception.class)
    public void appendMessage(String sessionUid, String role, String content,
                              String sourcesJson, String model) {
        ChatMessage message = new ChatMessage();
        message.setSessionUid(sessionUid);
        message.setRole(role);
        message.setContent(content);
        message.setSources(sourcesJson);
        message.setModel(model);
        message.setDeleted(0);
        message.setCreatedAt(LocalDateTime.now());
        messageMapper.insert(message);

        ChatSession session = findByUid(sessionUid);
        if (session != null) {
            int count = (session.getMessageCount() == null ? 0 : session.getMessageCount()) + 1;
            session.setMessageCount(count);
            if (count == 1 && "user".equals(role) && isDefaultTitle(session.getTitle())) {
                session.setTitle(truncateTitle(content));
            }
            session.setUpdatedAt(LocalDateTime.now());
            sessionMapper.updateById(session);
        }
    }

    /** 归属校验后逻辑删除会话；消息保留不级联物理删除。 */
    @Transactional(rollbackFor = Exception.class)
    public void deleteSession(String sessionUid, Long userId) {
        ChatSession session = requireOwnedSession(sessionUid, userId);
        session.setDeleted(1);
        session.setUpdatedAt(LocalDateTime.now());
        sessionMapper.updateById(session);
    }

    /** 当前用户的会话列表视图，附末条消息摘要。 */
    public List<SessionView> listViews(Long userId) {
        List<SessionView> views = new ArrayList<>();
        for (ChatSession session : listSessions(userId)) {
            List<ChatMessage> messages = listMessages(session.getSessionUid());
            String lastMessage = messages.isEmpty() ? ""
                    : snippet(messages.get(messages.size() - 1).getContent());
            views.add(new SessionView(
                    session.getSessionUid(),
                    session.getTitle(),
                    session.getCourseId(),
                    session.getMessageCount(),
                    lastMessage,
                    session.getCreatedAt(),
                    session.getUpdatedAt()
            ));
        }
        return views;
    }

    /** 会话详情：归属校验后返回完整消息列表。 */
    public SessionDetailView getDetail(String sessionUid, Long userId) {
        ChatSession session = requireOwnedSession(sessionUid, userId);
        List<MessageView> messages = listMessages(session.getSessionUid()).stream()
                .map(this::toMessageView)
                .toList();
        return new SessionDetailView(
                session.getSessionUid(),
                session.getTitle(),
                session.getCourseId(),
                session.getUpdatedAt(),
                messages
        );
    }

    private MessageView toMessageView(ChatMessage message) {
        return new MessageView(
                message.getRole(),
                message.getContent(),
                parseSources(message.getSources()),
                message.getCreatedAt()
        );
    }

    private List<SourceCitation> parseSources(String sourcesJson) {
        if (sourcesJson == null || sourcesJson.isBlank()) {
            return List.of();
        }
        try {
            return OBJECT_MAPPER.readValue(sourcesJson, SOURCES_TYPE);
        } catch (Exception e) {
            log.warn("溯源来源解析失败：{}", e.getMessage());
            return List.of();
        }
    }

    private static String snippet(String content) {
        if (content == null) {
            return "";
        }
        String trimmed = content.trim();
        return trimmed.length() > LAST_MESSAGE_LENGTH
                ? trimmed.substring(0, LAST_MESSAGE_LENGTH) + "…" : trimmed;
    }

    private ChatSession findByUid(String sessionUid) {
        if (sessionUid == null || sessionUid.isBlank()) {
            return null;
        }
        LambdaQueryWrapper<ChatSession> wrapper = new LambdaQueryWrapper<ChatSession>()
                .eq(ChatSession::getSessionUid, sessionUid)
                .eq(ChatSession::getDeleted, 0);
        return sessionMapper.selectOne(wrapper, false);
    }

    private static boolean isDefaultTitle(String title) {
        return title == null || title.isBlank() || DEFAULT_TITLE.equals(title);
    }

    private static String truncateTitle(String content) {
        if (content == null) {
            return DEFAULT_TITLE;
        }
        String trimmed = content.trim();
        if (trimmed.isEmpty()) {
            return DEFAULT_TITLE;
        }
        return trimmed.length() > TITLE_MAX_LENGTH
                ? trimmed.substring(0, TITLE_MAX_LENGTH) + "…" : trimmed;
    }
}
