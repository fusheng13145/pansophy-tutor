package com.pansophy.tutor.qa.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.pansophy.tutor.admin.entity.AiCallLog;
import com.pansophy.tutor.admin.mapper.AiCallLogMapper;
import com.pansophy.tutor.course.entity.Course;
import com.pansophy.tutor.course.service.CourseService;
import com.pansophy.tutor.engine.EngineClient;
import com.pansophy.tutor.engine.EngineEnvelope;
import com.pansophy.tutor.engine.EngineException;
import com.pansophy.tutor.engine.EngineRejectedException;
import com.pansophy.tutor.engine.EngineUnavailableException;
import com.pansophy.tutor.engine.SourceCitation;
import com.pansophy.tutor.qa.dto.QaAskRequest;
import com.pansophy.tutor.qa.dto.QaAskResponse;
import com.pansophy.tutor.qa.entity.ChatMessage;
import com.pansophy.tutor.qa.entity.ChatSession;
import com.pansophy.tutor.security.SecurityUtils;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 智能问答编排（QA-1 / QA-5 / QA-6 / QA-7）：会话归属与课程一致性校验后，
 * 从库内回灌有限历史，转发引擎问答链路，并落库双轮消息与 AI 调用用量。
 *
 * <p>落库顺序：先存本轮 user 消息 → 调用引擎 → 成功后存 assistant 消息（含溯源与模型）；
 * 引擎不可达时不写 assistant，user 提问保留。用量日志失败仅告警，不阻断主链路。
 */
@Service
public class QaService {

    private static final Logger log = LoggerFactory.getLogger(QaService.class);

    private static final String SCENE_ASK = "QA_ASK";
    private static final String SCENE_CONTINUE = "QA_CONTINUE";
    private static final String QA_PATH = "/api/v1/rag/ask";
    private static final int HISTORY_LIMIT = 20;

    private static final ObjectMapper OBJECT_MAPPER = new ObjectMapper();

    private final CourseService courseService;
    private final EngineClient engineClient;
    private final AiCallLogMapper aiCallLogMapper;
    private final ChatSessionService sessionService;

    public QaService(CourseService courseService,
                     EngineClient engineClient,
                     AiCallLogMapper aiCallLogMapper,
                     ChatSessionService sessionService) {
        this.courseService = courseService;
        this.engineClient = engineClient;
        this.aiCallLogMapper = aiCallLogMapper;
        this.sessionService = sessionService;
    }

    public QaAskResponse ask(QaAskRequest request) {
        Long userId = SecurityUtils.currentUserId();
        Long requestCourseId = request.courseId();
        String question = request.question().trim();

        ChatSession session = resolveSession(request.sessionId(), userId, requestCourseId);
        Long effectiveCourseId = session.getCourseId();
        String courseRef = resolveCourseRef(effectiveCourseId);
        boolean continued = !isNewSession(request.sessionId());

        List<Map<String, Object>> history = recentHistory(session.getSessionUid());

        // 先落库本轮提问：即使模型随后失败，历史中也保留用户问过什么。
        sessionService.appendMessage(session.getSessionUid(), "user", question, null, null);

        Map<String, Object> body = new LinkedHashMap<>();
        body.put("question", question);
        body.put("course_ref", courseRef);
        body.put("course_id", effectiveCourseId);
        body.put("chapter_id", request.chapterId());
        body.put("history", history);
        body.put("mode", normalizeMode(request.mode()));
        if (request.temperature() != null) {
            body.put("temperature", Math.max(0.0, Math.min(1.0, request.temperature())));
        }

        String scene = continued ? SCENE_CONTINUE : SCENE_ASK;
        long start = System.currentTimeMillis();
        try {
            EngineEnvelope envelope = engineClient.post(QA_PATH, body);
            JsonNode data = envelope.data() == null
                    ? OBJECT_MAPPER.createObjectNode() : envelope.data();
            int durationMs = (int) (System.currentTimeMillis() - start);

            String provider = textOrNull(data.path("provider").asText(""));
            String model = textOrNull(data.path("model").asText(""));
            String answer = data.path("answer").asText("");
            List<SourceCitation> sources = envelope.sources() == null ? List.of() : envelope.sources();

            sessionService.appendMessage(session.getSessionUid(), "assistant", answer,
                    serializeSources(sources), model);
            recordLog(effectiveCourseId, scene, 1, provider, model, durationMs, null,
                    session.getSessionUid());

            return new QaAskResponse(
                    session.getSessionUid(),
                    answer,
                    textOrNull(data.path("answer_mode").asText("")),
                    envelope.mode(),
                    provider,
                    model,
                    data.path("used_llm").asBoolean(false),
                    data.path("graph_degraded").asBoolean(false),
                    data.has("hits") ? data.get("hits") : null,
                    sources
            );
        } catch (EngineUnavailableException | EngineException | EngineRejectedException ex) {
            int durationMs = (int) (System.currentTimeMillis() - start);
            recordLog(effectiveCourseId, scene, 0, null, null, durationMs, ex.getMessage(),
                    session.getSessionUid());
            throw ex;
        }
    }

    /** 解析会话：带 sessionId 则校验归属与课程一致性，否则按请求课程新建。 */
    private ChatSession resolveSession(String sessionId, Long userId, Long requestCourseId) {
        if (sessionId == null || sessionId.isBlank()) {
            return sessionService.createSession(userId, requestCourseId);
        }
        ChatSession session = sessionService.requireOwnedSession(sessionId, userId);
        assertCourseConsistent(session, requestCourseId);
        // 会话绑定的课程可能已被移除，续用前复校验存在性。
        if (session.getCourseId() != null) {
            courseService.requireCourseEntity(session.getCourseId());
        }
        return session;
    }

    /** 课程会话与通识会话不得互相串用；课程会话必须与本次请求课程一致。 */
    private void assertCourseConsistent(ChatSession session, Long requestCourseId) {
        Long sessionCourseId = session.getCourseId();
        if (sessionCourseId != null) {
            if (requestCourseId == null) {
                throw new com.pansophy.tutor.common.exception.BusinessException(
                        com.pansophy.tutor.common.exception.ErrorCode.BAD_REQUEST,
                        "课程会话必须携带课程 ID");
            }
            if (!sessionCourseId.equals(requestCourseId)) {
                throw new com.pansophy.tutor.common.exception.BusinessException(
                        com.pansophy.tutor.common.exception.ErrorCode.BAD_REQUEST,
                        "会话所属课程与本次请求不一致");
            }
        } else if (requestCourseId != null) {
            throw new com.pansophy.tutor.common.exception.BusinessException(
                    com.pansophy.tutor.common.exception.ErrorCode.BAD_REQUEST,
                    "通识会话不能指定课程");
        }
    }

    /** 仅接受四种受控模式，未知值回退混合检索，避免旧前端请求失败。 */
    private static String normalizeMode(String mode) {
        return switch (mode == null ? "" : mode) {
            case "graph", "vector", "llm" -> mode;
            default -> "hybrid";
        };
    }

    private String resolveCourseRef(Long courseId) {        if (courseId == null) {
            return null;
        }
        Course course = courseService.requireCourseEntity(courseId);
        return course.getCode();
    }

    /** 回灌最近 HISTORY_LIMIT 条 user/assistant 消息，保持时间顺序。 */
    private List<Map<String, Object>> recentHistory(String sessionUid) {
        List<ChatMessage> stored = sessionService.listMessages(sessionUid);
        List<Map<String, Object>> history = new ArrayList<>();
        int start = Math.max(0, stored.size() - HISTORY_LIMIT);
        for (int i = start; i < stored.size(); i++) {
            ChatMessage message = stored.get(i);
            if (message.getRole() == null || message.getContent() == null
                    || message.getContent().isBlank()) {
                continue;
            }
            if (!"user".equals(message.getRole()) && !"assistant".equals(message.getRole())) {
                continue;
            }
            Map<String, Object> entry = new LinkedHashMap<>();
            entry.put("role", message.getRole());
            entry.put("content", message.getContent());
            history.add(entry);
        }
        return history;
    }

    private void recordLog(Long courseId, String scene, int success, String provider,
                           String model, int durationMs, String errorMsg, String sessionUid) {
        try {
            AiCallLog entry = new AiCallLog();
            entry.setUserId(SecurityUtils.currentUserId());
            entry.setCourseId(courseId);
            entry.setSessionUid(sessionUid);
            entry.setScene(scene);
            entry.setProvider(provider);
            entry.setModel(model);
            entry.setDurationMs(durationMs);
            entry.setSuccess(success);
            entry.setErrorMsg(errorMsg);
            entry.setCreatedAt(LocalDateTime.now());
            aiCallLogMapper.insert(entry);
        } catch (Exception logException) {
            log.warn("AI 调用用量日志写入失败：{}", logException.getMessage());
        }
    }

    private static String serializeSources(List<SourceCitation> sources) {
        if (sources == null || sources.isEmpty()) {
            return null;
        }
        try {
            return OBJECT_MAPPER.writeValueAsString(sources);
        } catch (Exception e) {
            log.warn("溯源来源序列化失败：{}", e.getMessage());
            return null;
        }
    }

    private static boolean isNewSession(String sessionId) {
        return sessionId == null || sessionId.isBlank();
    }

    private static String textOrNull(String value) {
        return value == null || value.isBlank() ? null : value;
    }
}
