package com.pansophy.tutor.qa.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.pansophy.tutor.admin.entity.AiCallLog;
import com.pansophy.tutor.admin.mapper.AiCallLogMapper;
import com.pansophy.tutor.course.entity.Course;
import com.pansophy.tutor.course.service.CourseService;
import com.pansophy.tutor.engine.EngineClient;
import com.pansophy.tutor.engine.EngineEnvelope;
import com.pansophy.tutor.engine.EngineException;
import com.pansophy.tutor.engine.EngineUnavailableException;
import com.pansophy.tutor.qa.dto.QaAskRequest;
import com.pansophy.tutor.qa.dto.QaAskResponse;
import com.pansophy.tutor.qa.dto.QaMessage;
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
 * 智能问答编排（QA-1 / QA-5 / QA-6）：课程归属校验后转发引擎问答链路，并按用户 / 课程
 * 记录 AI 调用用量。
 *
 * <p>边界：会话与历史持久化属 T3.5；本轮 history 由调用方透传，sessionUid 暂为空。
 * 引擎不可达或返回 UNAVAILABLE 时由 {@link EngineClient} 抛异常，经全局处理器转 503，
 * 不伪装成功；用量日志在失败时同样落库，success 置 0。
 */
@Service
public class QaService {

    private static final Logger log = LoggerFactory.getLogger(QaService.class);

    private static final String SCENE_ASK = "QA_ASK";
    private static final String QA_PATH = "/api/v1/rag/ask";

    private final CourseService courseService;
    private final EngineClient engineClient;
    private final AiCallLogMapper aiCallLogMapper;

    public QaService(CourseService courseService,
                     EngineClient engineClient,
                     AiCallLogMapper aiCallLogMapper) {
        this.courseService = courseService;
        this.engineClient = engineClient;
        this.aiCallLogMapper = aiCallLogMapper;
    }

    public QaAskResponse ask(QaAskRequest request) {
        Long courseId = request.courseId();
        String courseRef = null;
        if (courseId != null) {
            Course course = courseService.requireCourseEntity(courseId);
            courseRef = course.getCode();
        }

        Map<String, Object> body = new LinkedHashMap<>();
        body.put("question", request.question().trim());
        body.put("course_ref", courseRef);
        body.put("course_id", courseId);
        body.put("chapter_id", request.chapterId());
        body.put("history", historyPayload(request.history()));

        long start = System.currentTimeMillis();
        try {
            EngineEnvelope envelope = engineClient.post(QA_PATH, body);
            JsonNode data = envelope.data() == null
                    ? mapperNode() : envelope.data();
            int durationMs = (int) (System.currentTimeMillis() - start);

            String provider = textOrNull(data.path("provider").asText(""));
            String model = textOrNull(data.path("model").asText(""));
            recordLog(courseId, SCENE_ASK, 1, provider, model, durationMs, null);

            return new QaAskResponse(
                    data.path("answer").asText(""),
                    envelope.mode(),
                    provider,
                    model,
                    data.path("used_llm").asBoolean(false),
                    data.path("graph_degraded").asBoolean(false),
                    data.has("hits") ? data.get("hits") : null,
                    envelope.sources()
            );
        } catch (EngineUnavailableException | EngineException ex) {
            int durationMs = (int) (System.currentTimeMillis() - start);
            recordLog(courseId, SCENE_ASK, 0, null, null, durationMs, ex.getMessage());
            throw ex;
        }
    }

    private static List<Map<String, Object>> historyPayload(List<QaMessage> history) {
        List<Map<String, Object>> payload = new ArrayList<>();
        if (history == null) {
            return payload;
        }
        for (QaMessage message : history) {
            if (message.role() != null && message.content() != null) {
                Map<String, Object> entry = new LinkedHashMap<>();
                entry.put("role", message.role());
                entry.put("content", message.content());
                payload.add(entry);
            }
        }
        return payload;
    }

    private void recordLog(Long courseId, String scene, int success, String provider,
                           String model, int durationMs, String errorMsg) {
        try {
            AiCallLog entry = new AiCallLog();
            entry.setUserId(SecurityUtils.currentUserId());
            entry.setCourseId(courseId);
            entry.setSessionUid(null);
            entry.setScene(scene);
            entry.setProvider(provider);
            entry.setModel(model);
            entry.setDurationMs(durationMs);
            entry.setSuccess(success);
            entry.setErrorMsg(errorMsg);
            entry.setCreatedAt(LocalDateTime.now());
            aiCallLogMapper.insert(entry);
        } catch (Exception logException) {
            // 用量日志失败不阻断主问答链路。
            log.warn("AI 调用用量日志写入失败：{}", logException.getMessage());
        }
    }

    private static String textOrNull(String value) {
        return value == null || value.isBlank() ? null : value;
    }

    private static JsonNode mapperNode() {
        return new com.fasterxml.jackson.databind.ObjectMapper().createObjectNode();
    }
}
