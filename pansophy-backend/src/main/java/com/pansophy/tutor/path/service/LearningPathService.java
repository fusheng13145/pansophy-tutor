package com.pansophy.tutor.path.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.fasterxml.jackson.databind.JsonNode;
import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;
import com.pansophy.tutor.course.entity.Course;
import com.pansophy.tutor.course.service.CourseService;
import com.pansophy.tutor.engine.EngineClient;
import com.pansophy.tutor.path.dto.PathEdgeView;
import com.pansophy.tutor.path.dto.PathNodeView;
import com.pansophy.tutor.path.dto.PathPlanView;
import com.pansophy.tutor.path.entity.LearningPath;
import com.pansophy.tutor.path.entity.LearningPathNode;
import com.pansophy.tutor.path.mapper.LearningPathMapper;
import com.pansophy.tutor.path.mapper.LearningPathNodeMapper;
import com.pansophy.tutor.security.CurrentUser;
import com.pansophy.tutor.security.Role;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.util.UriComponentsBuilder;

import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.stream.Collectors;

/**
 * 学习路径编排（T5.4 / LP-1 ~ LP-4）：
 *
 * <p>路径结构由引擎沿前驱依赖实时反查并拓扑排序；后端负责课程存在性校验、学生个人
 * 路径身份与节点学习状态留痕。教师仅做课程路径只读预览，不落个人学情；管理员不可见。</p>
 *
 * <p>状态口径：节点 {@code NOT_STARTED / LEARNING / LEARNED}；路径级 COMPLETED 由
 * 节点全部已学推导并回写，不提供主动放弃 / 暂停状态机。</p>
 */
@Service
public class LearningPathService {

    private static final String STATUS_NOT_STARTED = "NOT_STARTED";
    private static final String STATUS_LEARNING = "LEARNING";
    private static final String STATUS_LEARNED = "LEARNED";
    private static final List<String> NODE_STATUSES =
            List.of(STATUS_NOT_STARTED, STATUS_LEARNING, STATUS_LEARNED);

    private static final String PATH_IN_PROGRESS = "IN_PROGRESS";
    private static final String PATH_COMPLETED = "COMPLETED";
    private static final String PATH_ABANDONED = "ABANDONED";

    private final CourseService courseService;
    private final EngineClient engineClient;
    private final LearningPathMapper pathMapper;
    private final LearningPathNodeMapper nodeMapper;

    public LearningPathService(CourseService courseService,
                               EngineClient engineClient,
                               LearningPathMapper pathMapper,
                               LearningPathNodeMapper nodeMapper) {
        this.courseService = courseService;
        this.engineClient = engineClient;
        this.pathMapper = pathMapper;
        this.nodeMapper = nodeMapper;
    }

    /**
     * 生成或预览路径：学生落库复用，教师只读预览。
     *
     * @param courseId 课程主键
     * @param target  目标知识点名称
     * @param user     当前登录用户
     */
    public PathPlanView generateOrPreview(Long courseId, String target, CurrentUser user) {
        Course course = courseService.requireCourseEntity(courseId);
        JsonNode plan = fetchPlan(course.getCode(), target);

        boolean matched = plan.path("matched").asBoolean(false);
        if (!matched) {
            return PathPlanView.empty(plan.path("message").asText("未在图谱中找到目标知识点"));
        }
        String hitTarget = plan.path("target").asText();

        boolean persist = Role.STUDENT.name().equals(user.role());
        Map<String, String> statusByRef = Map.of();
        if (persist) {
            LearningPath path = requireOrCreatePath(course, hitTarget, user.userId());
            statusByRef = refreshStoredNodes(path, plan);
        }

        List<PathNodeView> nodes = buildNodeViews(plan, statusByRef, persist);
        List<PathEdgeView> edges = buildEdgeViews(plan);
        int depth = plan.path("depth").asInt(0);
        return new PathPlanView(true, hitTarget, null, depth, nodes, edges);
    }

    /** 回读当前学生在该课程的最新路径；无路径返回空计划。 */
    public PathPlanView myPath(Long courseId, Long userId) {
        Course course = courseService.requireCourseEntity(courseId);
        LearningPath path = findActivePath(userId, courseId, null);
        if (path == null) {
            return PathPlanView.empty("暂无学习路径，请先选择目标知识点生成");
        }

        JsonNode plan = fetchPlan(course.getCode(), path.getTargetRef());
        List<LearningPathNode> stored = listStoredNodes(path.getId());
        Map<String, JsonNode> graphByRef = plan.isMissingNode()
                ? Map.of()
                : collectGraphNodes(plan);

        List<PathNodeView> nodes = new ArrayList<>();
        for (LearningPathNode storedNode : stored) {
            JsonNode graph = graphByRef.get(storedNode.getNodeRef());
            nodes.add(toStoredNodeView(storedNode, graph));
        }
        List<PathEdgeView> edges = plan.isMissingNode() ? List.of() : buildEdgeViews(plan);
        return new PathPlanView(true, path.getTargetRef(), null,
                plan.path("depth").asInt(0), nodes, edges);
    }

    /** 更新路径节点学习状态；归属当前学生，路径与节点均须命中。 */
    @Transactional(rollbackFor = Exception.class)
    public void updateNodeStatus(Long courseId, String nodeRef, String status, Long userId) {
        if (!NODE_STATUSES.contains(status)) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "非法学习状态：" + status);
        }
        LearningPath path = findActivePath(userId, courseId, null);
        if (path == null) {
            throw new BusinessException(ErrorCode.NOT_FOUND, "学习路径不存在");
        }
        LearningPathNode node = nodeMapper.selectOne(
                new LambdaQueryWrapper<LearningPathNode>()
                        .eq(LearningPathNode::getPathId, path.getId())
                        .eq(LearningPathNode::getNodeRef, nodeRef),
                false);
        if (node == null) {
            throw new BusinessException(ErrorCode.NOT_FOUND, "路径节点不存在：" + nodeRef);
        }
        LocalDateTime now = LocalDateTime.now();
        node.setStatus(status);
        node.setUpdatedAt(now);
        nodeMapper.updateById(node);

        syncPathCompletion(path.getId());
    }

    // ── 内部编排 ──────────────────────────────────────────────────────────────

    private JsonNode fetchPlan(String courseRef, String target) {
        String path = UriComponentsBuilder.fromPath("/api/v1/kg/path")
                .queryParam("course_ref", courseRef)
                .queryParam("target", target)
                .build().toUriString();
        return engineClient.get(path).data();
    }

    private LearningPath requireOrCreatePath(Course course, String targetRef, Long userId) {
        LearningPath existing = findActivePath(userId, course.getId(), targetRef);
        if (existing != null) {
            return existing;
        }
        LocalDateTime now = LocalDateTime.now();
        LearningPath path = new LearningPath();
        path.setPathUid(UUID.randomUUID().toString());
        path.setUserId(userId);
        path.setCourseId(course.getId());
        path.setTargetRef(targetRef);
        path.setTitle("学习路径：" + targetRef);
        path.setStatus(PATH_IN_PROGRESS);
        path.setCreatedAt(now);
        path.setUpdatedAt(now);
        pathMapper.insert(path);
        return path;
    }

    /** 按引擎最新顺序刷新节点；按 nodeRef 保留已有学习状态。 */
    private Map<String, String> refreshStoredNodes(LearningPath path, JsonNode plan) {
        List<LearningPathNode> oldNodes = listStoredNodes(path.getId());
        Map<String, String> oldStatus = oldNodes.stream()
                .collect(Collectors.toMap(LearningPathNode::getNodeRef,
                        LearningPathNode::getStatus, (a, b) -> a));

        nodeMapper.delete(new LambdaQueryWrapper<LearningPathNode>()
                .eq(LearningPathNode::getPathId, path.getId()));

        LocalDateTime now = LocalDateTime.now();
        Map<String, String> persisted = new LinkedHashMap<>();
        int index = 0;
        for (JsonNode graphNode : plan.path("nodes")) {
            String ref = graphNode.path("name").asText();
            LearningPathNode node = new LearningPathNode();
            node.setPathId(path.getId());
            node.setNodeRef(ref);
            node.setOrderIndex(index++);
            node.setStatus(oldStatus.getOrDefault(ref, STATUS_NOT_STARTED));
            node.setCreatedAt(now);
            node.setUpdatedAt(now);
            nodeMapper.insert(node);
            persisted.put(ref, node.getStatus());
        }

        path.setUpdatedAt(now);
        pathMapper.updateById(path);
        return persisted;
    }

    private List<LearningPathNode> listStoredNodes(Long pathId) {
        return nodeMapper.selectList(new LambdaQueryWrapper<LearningPathNode>()
                .eq(LearningPathNode::getPathId, pathId)
                .orderByAsc(LearningPathNode::getOrderIndex, LearningPathNode::getId));
    }

    private LearningPath findActivePath(Long userId, Long courseId, String targetRef) {
        LambdaQueryWrapper<LearningPath> wrapper = new LambdaQueryWrapper<LearningPath>()
                .eq(LearningPath::getUserId, userId)
                .eq(LearningPath::getCourseId, courseId)
                .ne(LearningPath::getStatus, PATH_ABANDONED);
        if (targetRef != null) {
            wrapper.eq(LearningPath::getTargetRef, targetRef);
        }
        wrapper.orderByDesc(LearningPath::getUpdatedAt, LearningPath::getId);
        return pathMapper.selectOne(wrapper, false);
    }

    private Map<String, JsonNode> collectGraphNodes(JsonNode plan) {
        Map<String, JsonNode> byRef = new LinkedHashMap<>();
        for (JsonNode node : plan.path("nodes")) {
            byRef.put(node.path("name").asText(), node);
        }
        return byRef;
    }

    private List<PathNodeView> buildNodeViews(JsonNode plan,
                                              Map<String, String> statusByRef,
                                              boolean persist) {
        List<PathNodeView> views = new ArrayList<>();
        int index = 0;
        for (JsonNode node : plan.path("nodes")) {
            String ref = node.path("name").asText();
            String learnStatus = persist
                    ? statusByRef.getOrDefault(ref, STATUS_NOT_STARTED)
                    : STATUS_NOT_STARTED;
            views.add(toNodeView(node, ref, index++, learnStatus));
        }
        return views;
    }

    private PathNodeView toStoredNodeView(LearningPathNode stored, JsonNode graph) {
        JsonNode fallback = graph == null ? null : graph;
        String type = fallback == null ? null : fallback.path("type").asText(null);
        String definition = fallback == null ? null : fallback.path("definition").asText(null);
        String chapter = fallback == null ? null : fallback.path("chapter").asText(null);
        List<String> aliases = fallback == null ? List.of() : textList(fallback.path("aliases"));
        return new PathNodeView(stored.getNodeRef(), type, definition, chapter, aliases,
                stored.getOrderIndex(), stored.getStatus());
    }

    private PathNodeView toNodeView(JsonNode node, String ref, int index, String learnStatus) {
        return new PathNodeView(
                ref,
                node.path("type").asText(null),
                node.path("definition").asText(null),
                node.path("chapter").asText(null),
                textList(node.path("aliases")),
                index,
                learnStatus);
    }

    private List<PathEdgeView> buildEdgeViews(JsonNode plan) {
        List<PathEdgeView> edges = new ArrayList<>();
        for (JsonNode edge : plan.path("edges")) {
            edges.add(new PathEdgeView(
                    edge.path("source").asText(),
                    edge.path("target").asText(),
                    edge.path("type").asText()));
        }
        return edges;
    }

    /** 节点全部已学时回写路径完成态；否则保持进行中。 */
    private void syncPathCompletion(Long pathId) {
        List<LearningPathNode> nodes = listStoredNodes(pathId);
        if (nodes.isEmpty()) {
            return;
        }
        boolean allLearned = nodes.stream().allMatch(n -> STATUS_LEARNED.equals(n.getStatus()));
        LearningPath path = pathMapper.selectById(pathId);
        if (path == null) {
            return;
        }
        path.setStatus(allLearned ? PATH_COMPLETED : PATH_IN_PROGRESS);
        path.setUpdatedAt(LocalDateTime.now());
        pathMapper.updateById(path);
    }

    private static List<String> textList(JsonNode array) {
        if (array == null || !array.isArray()) {
            return List.of();
        }
        List<String> values = new ArrayList<>();
        for (JsonNode item : array) {
            values.add(item.asText());
        }
        return values;
    }
}
