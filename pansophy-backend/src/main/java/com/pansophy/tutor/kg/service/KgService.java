package com.pansophy.tutor.kg.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.pansophy.tutor.admin.service.OperationLogWriter;
import com.pansophy.tutor.course.entity.Course;
import com.pansophy.tutor.course.service.CourseService;
import com.pansophy.tutor.engine.EngineClient;
import com.pansophy.tutor.kg.dto.KgMergeRequest;
import com.pansophy.tutor.kg.dto.KgNodeCreateRequest;
import com.pansophy.tutor.kg.dto.KgNodeUpdateRequest;
import com.pansophy.tutor.kg.dto.KgRelationRequest;
import com.pansophy.tutor.kg.dto.KgStatusRequest;
import org.springframework.stereotype.Service;
import org.springframework.web.util.UriComponentsBuilder;

import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Optional;

/**
 * 课程图谱维护编排（CR-1 ~ CR-7）：先做课程对象归属校验，再经 {@link EngineClient}
 * 转发到 AI 引擎的图谱管理端点；写操作同步落审计留痕。
 *
 * <p>归属口径：图谱主键在引擎侧以课程编号（code）为 {@code course_ref}；后端以课程主键
 * 做存在性与归属校验，不把内部自增 id 暴露给引擎。
 */
@Service
public class KgService {

    private static final String BASE = "/api/v1/kg";

    private final CourseService courseService;
    private final EngineClient engineClient;
    private final OperationLogWriter auditWriter;

    public KgService(CourseService courseService,
                     EngineClient engineClient,
                     OperationLogWriter auditWriter) {
        this.courseService = courseService;
        this.engineClient = engineClient;
        this.auditWriter = auditWriter;
    }

    // ── 查询（CR-1 / CR-5）────────────────────────────────────────────────────

    public JsonNode listNodes(Long courseId, String status) {
        String courseRef = courseService.requireCourseEntity(courseId).getCode();
        String path = UriComponentsBuilder.fromPath(BASE + "/nodes")
                .queryParam("course_ref", courseRef)
                .queryParamIfPresent("status", Optional.ofNullable(status))
                .build().toUriString();
        return engineClient.get(path).data();
    }

    public JsonNode listRelations(Long courseId) {
        String courseRef = courseService.requireCourseEntity(courseId).getCode();
        String path = UriComponentsBuilder.fromPath(BASE + "/relations")
                .queryParam("course_ref", courseRef)
                .build().toUriString();
        return engineClient.get(path).data();
    }

    public JsonNode suggestMerges(Long courseId) {
        String courseRef = courseService.requireCourseEntity(courseId).getCode();
        String path = UriComponentsBuilder.fromPath(BASE + "/suggestions")
                .queryParam("course_ref", courseRef)
                .build().toUriString();
        return engineClient.get(path).data();
    }

    // ── 知识点写操作（CR-2 / CR-3 / CR-4）─────────────────────────────────────

    public JsonNode createNode(Long courseId, KgNodeCreateRequest request) {
        Course course = requireWritable(courseId);
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("name", request.name());
        body.put("definition", request.definition());
        body.put("type", request.type());
        body.put("aliases", request.aliases());
        body.put("chapter", request.chapter());
        body.put("chapter_ref", request.chapterRef());

        String path = queryPath(BASE + "/nodes", course.getCode());
        JsonNode data = engineClient.post(path, body).data();
        auditWriter.recordSuccess("KG", "CREATE", "NODE", request.name(),
                "POST " + path, "录入知识点：" + request.name());
        return data;
    }

    public JsonNode updateNode(Long courseId, String name, KgNodeUpdateRequest request) {
        Course course = requireWritable(courseId);
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("new_name", request.newName());
        body.put("definition", request.definition());
        body.put("aliases", request.aliases());
        body.put("chapter", request.chapter());

        String path = queryPath(BASE + "/nodes/" + encode(name), course.getCode());
        JsonNode data = engineClient.put(path, body).data();
        auditWriter.recordSuccess("KG", "UPDATE", "NODE", name,
                "PUT " + path, "编辑知识点：" + name);
        return data;
    }

    public JsonNode deleteNode(Long courseId, String name) {
        Course course = requireWritable(courseId);
        String path = queryPath(BASE + "/nodes/" + encode(name), course.getCode());
        JsonNode data = engineClient.delete(path).data();
        auditWriter.recordSuccess("KG", "DELETE", "NODE", name,
                "DELETE " + path, "删除知识点及关联关系：" + name);
        return data;
    }

    public JsonNode changeStatus(Long courseId, String name, KgStatusRequest request) {
        Course course = requireWritable(courseId);
        Map<String, Object> body = Map.of("status", request.status());
        String path = queryPath(BASE + "/nodes/" + encode(name) + "/status", course.getCode());
        JsonNode data = engineClient.post(path, body).data();
        auditWriter.recordSuccess("KG", "STATE_CHANGE", "NODE", name,
                "POST " + path, "知识点状态流转为 " + request.status() + "：" + name);
        return data;
    }

    public JsonNode mergeNodes(Long courseId, KgMergeRequest request) {
        Course course = requireWritable(courseId);
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("primary", request.primary());
        body.put("duplicates", request.duplicates());

        String path = queryPath(BASE + "/merge", course.getCode());
        JsonNode data = engineClient.post(path, body).data();
        auditWriter.recordSuccess("KG", "UPDATE", "MERGE", request.primary(),
                "POST " + path, "合并知识点：" + request.primary()
                        + " ← " + String.join("、", request.duplicates()));
        return data;
    }

    // ── 关系写操作（CR-6 / CR-7）──────────────────────────────────────────────

    public JsonNode createRelation(Long courseId, KgRelationRequest request) {
        Course course = requireWritable(courseId);
        Map<String, Object> body = relationBody(request);
        String path = queryPath(BASE + "/relations", course.getCode());
        JsonNode data = engineClient.post(path, body).data();
        auditWriter.recordSuccess("KG", "CREATE", "RELATION", relationKey(request.source(), request.target()),
                "POST " + path, "建立关系：" + relationKey(request.source(), request.target()));
        return data;
    }

    public JsonNode updateRelation(Long courseId, KgRelationRequest request) {
        Course course = requireWritable(courseId);
        Map<String, Object> body = relationBody(request);
        String path = queryPath(BASE + "/relations", course.getCode());
        JsonNode data = engineClient.put(path, body).data();
        auditWriter.recordSuccess("KG", "UPDATE", "RELATION", relationKey(request.source(), request.target()),
                "PUT " + path, "调整关系：" + relationKey(request.source(), request.target()));
        return data;
    }

    public JsonNode deleteRelation(Long courseId, String source, String target) {
        Course course = requireWritable(courseId);
        String path = UriComponentsBuilder.fromPath(BASE + "/relations")
                .queryParam("course_ref", course.getCode())
                .queryParam("source", source)
                .queryParam("target", target)
                .build().toUriString();
        JsonNode data = engineClient.delete(path).data();
        auditWriter.recordSuccess("KG", "DELETE", "RELATION", relationKey(source, target),
                "DELETE " + path, "移除关系：" + relationKey(source, target));
        return data;
    }

    // ── 内部辅助 ───────────────────────────────────────────────────────────────

    private Map<String, Object> relationBody(KgRelationRequest request) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("source", request.source());
        body.put("target", request.target());
        body.put("type", request.type());
        body.put("raw_label", request.rawLabel());
        body.put("confidence", request.confidence());
        return body;
    }

    private Course requireWritable(Long courseId) {
        return courseService.requireWritableCourse(courseId);
    }

    private static String queryPath(String path, String courseRef) {
        return UriComponentsBuilder.fromPath(path)
                .queryParam("course_ref", courseRef)
                .build().toUriString();
    }

    private static String relationKey(String source, String target) {
        return source + " -> " + target;
    }

    private static String encode(String value) {
        return URLEncoder.encode(value == null ? "" : value, StandardCharsets.UTF_8);
    }
}
