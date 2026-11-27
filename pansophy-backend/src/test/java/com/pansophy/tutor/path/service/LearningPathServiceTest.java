package com.pansophy.tutor.path.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;
import com.pansophy.tutor.course.entity.Course;
import com.pansophy.tutor.course.service.CourseService;
import com.pansophy.tutor.engine.EngineClient;
import com.pansophy.tutor.engine.EngineEnvelope;
import com.pansophy.tutor.path.dto.PathPlanView;
import com.pansophy.tutor.path.entity.LearningPath;
import com.pansophy.tutor.path.entity.LearningPathNode;
import com.pansophy.tutor.path.mapper.LearningPathMapper;
import com.pansophy.tutor.path.mapper.LearningPathNodeMapper;
import com.pansophy.tutor.security.CurrentUser;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class LearningPathServiceTest {

    private final ObjectMapper mapper = new ObjectMapper();
    private CourseService courseService;
    private EngineClient engineClient;
    private LearningPathMapper pathMapper;
    private LearningPathNodeMapper nodeMapper;
    private LearningPathService service;

    @BeforeEach
    void setUp() {
        courseService = mock(CourseService.class);
        engineClient = mock(EngineClient.class);
        pathMapper = mock(LearningPathMapper.class);
        nodeMapper = mock(LearningPathNodeMapper.class);
        service = new LearningPathService(courseService, engineClient, pathMapper, nodeMapper);

        Course course = new Course();
        course.setId(1L);
        course.setCode("CS101");
        when(courseService.requireCourseEntity(1L)).thenReturn(course);
    }

    private EngineEnvelope envelope(JsonNode data) {
        return new EngineEnvelope(0, "ok", "FULL", data, List.of());
    }

    private JsonNode samplePlan(boolean matched) {
        var plan = mapper.createObjectNode();
        plan.put("matched", matched);
        plan.put("target", "TCP协议");
        plan.put("depth", 2);
        var nodes = plan.putArray("nodes");
        for (String name : List.of("协议基础", "TCP协议")) {
            var node = nodes.addObject();
            node.put("name", name);
            node.put("type", "CONCEPT");
            node.put("definition", "定义");
            node.put("chapter", "ch-1");
            node.putArray("aliases");
        }
        var edges = plan.putArray("edges");
        var edge = edges.addObject();
        edge.put("source", "协议基础");
        edge.put("target", "TCP协议");
        edge.put("type", "PRECEDES");
        return plan;
    }

    @Test
    void studentGeneratesPathPersistsNodesWithDefaultStatus() {
        when(engineClient.get(anyString())).thenReturn(envelope(samplePlan(true)));
        when(pathMapper.selectOne(any(), eq(false))).thenReturn(null);
        CurrentUser student = new CurrentUser(3L, "student", "STUDENT");

        PathPlanView view = service.generateOrPreview(1L, "TCP协议", student);

        assertTrue(view.matched());
        assertEquals(List.of("协议基础", "TCP协议"),
                view.nodes().stream().map(n -> n.nodeRef()).toList());
        assertEquals("NOT_STARTED", view.nodes().get(0).learnStatus());
        verify(pathMapper).insert(any(LearningPath.class));
        verify(nodeMapper, org.mockito.Mockito.times(2)).insert(any(LearningPathNode.class));

        ArgumentCaptor<String> url = ArgumentCaptor.forClass(String.class);
        verify(engineClient).get(url.capture());
        assertTrue(url.getValue().contains("/api/v1/kg/path"));
        assertTrue(url.getValue().contains("course_ref=CS101"));
    }

    @Test
    void teacherPreviewDoesNotPersistPersonalPath() {
        when(engineClient.get(anyString())).thenReturn(envelope(samplePlan(true)));
        CurrentUser teacher = new CurrentUser(2L, "teacher", "TEACHER");

        PathPlanView view = service.generateOrPreview(1L, "TCP协议", teacher);

        assertTrue(view.matched());
        verify(pathMapper, never()).insert(any(LearningPath.class));
        verify(nodeMapper, never()).insert(any(LearningPathNode.class));
    }

    @Test
    void unmatchedTargetReturnsEmptyPlanWithoutPersistence() {
        when(engineClient.get(anyString())).thenReturn(envelope(samplePlan(false)));
        CurrentUser student = new CurrentUser(3L, "student", "STUDENT");

        PathPlanView view = service.generateOrPreview(1L, "不存在", student);

        assertFalse(view.matched());
        assertTrue(view.nodes().isEmpty());
        verify(pathMapper, never()).insert(any(LearningPath.class));
    }

    @Test
    void updateNodeStatusRejectsInvalidStatus() {
        BusinessException ex = assertThrows(BusinessException.class,
                () -> service.updateNodeStatus(1L, "TCP协议", "ABANDONED", 3L));
        assertEquals(ErrorCode.BAD_REQUEST, ex.getCode());
    }

    @Test
    void updateNodeStatusMarksPathCompletedWhenAllLearned() {
        LearningPath path = new LearningPath();
        path.setId(10L);
        path.setUserId(3L);
        path.setCourseId(1L);
        path.setStatus("IN_PROGRESS");
        when(pathMapper.selectOne(any(), eq(false))).thenReturn(path);
        when(pathMapper.selectById(10L)).thenReturn(path);

        LearningPathNode node = new LearningPathNode();
        node.setId(1L);
        node.setPathId(10L);
        node.setNodeRef("TCP协议");
        node.setStatus("LEARNED");
        when(nodeMapper.selectOne(any(), eq(false))).thenReturn(node);
        when(nodeMapper.selectList(any())).thenReturn(List.of(node, node));

        service.updateNodeStatus(1L, "TCP协议", "LEARNED", 3L);

        verify(nodeMapper).updateById(any(LearningPathNode.class));
        ArgumentCaptor<LearningPath> captor = ArgumentCaptor.forClass(LearningPath.class);
        verify(pathMapper).updateById(captor.capture());
        assertEquals("COMPLETED", captor.getValue().getStatus());
    }

    @Test
    void myPathReturnsEmptyWhenNoStoredPath() {
        when(pathMapper.selectOne(any(), eq(false))).thenReturn(null);

        PathPlanView view = service.myPath(1L, 3L);

        assertFalse(view.matched());
        assertTrue(view.nodes().isEmpty());
    }
}
