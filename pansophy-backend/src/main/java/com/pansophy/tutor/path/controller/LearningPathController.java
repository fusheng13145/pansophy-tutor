package com.pansophy.tutor.path.controller;

import com.pansophy.tutor.common.ApiResponse;
import com.pansophy.tutor.path.dto.NodeStatusRequest;
import com.pansophy.tutor.path.dto.PathPlanView;
import com.pansophy.tutor.path.dto.PlanRequest;
import com.pansophy.tutor.path.service.LearningPathService;
import com.pansophy.tutor.security.SecurityUtils;
import jakarta.validation.Valid;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * 学习路径接口（T5.4 / LP-1 ~ LP-4）：
 * 学生生成并跟踪本人路径；教师只读预览课程路径；管理员不可见。
 */
@RestController
@RequestMapping("/api/v1/courses/{courseId}/learning-paths")
public class LearningPathController {

    private final LearningPathService pathService;

    public LearningPathController(LearningPathService pathService) {
        this.pathService = pathService;
    }

    /** 生成或刷新路径：学生落库复用，教师只读预览。 */
    @PostMapping
    @PreAuthorize("hasAnyRole('STUDENT', 'TEACHER')")
    public ApiResponse<PathPlanView> generate(@PathVariable Long courseId,
                                              @Valid @RequestBody PlanRequest request) {
        return ApiResponse.ok(
                pathService.generateOrPreview(courseId, request.target(), SecurityUtils.currentUser()));
    }

    /** 回读当前学生在该课程的最新路径与学习状态。 */
    @GetMapping
    @PreAuthorize("hasRole('STUDENT')")
    public ApiResponse<PathPlanView> mine(@PathVariable Long courseId) {
        return ApiResponse.ok(pathService.myPath(courseId, SecurityUtils.currentUserId()));
    }

    /** 更新路径节点学习状态。 */
    @PutMapping("/nodes/{nodeRef}/status")
    @PreAuthorize("hasRole('STUDENT')")
    public ApiResponse<Void> updateNodeStatus(@PathVariable Long courseId,
                                              @PathVariable String nodeRef,
                                              @Valid @RequestBody NodeStatusRequest request) {
        pathService.updateNodeStatus(courseId, nodeRef, request.status(), SecurityUtils.currentUserId());
        return ApiResponse.ok(null);
    }
}
