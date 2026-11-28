package com.pansophy.tutor.kg.controller;

import com.fasterxml.jackson.databind.JsonNode;
import com.pansophy.tutor.common.ApiResponse;
import com.pansophy.tutor.kg.dto.KgMergeRequest;
import com.pansophy.tutor.kg.dto.KgNodeCreateRequest;
import com.pansophy.tutor.kg.dto.KgNodeUpdateRequest;
import com.pansophy.tutor.kg.dto.KgRelationRequest;
import com.pansophy.tutor.kg.dto.KgStatusRequest;
import com.pansophy.tutor.kg.service.KgService;
import jakarta.validation.Valid;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/**
 * 课程知识图谱维护接口（CR-1 ~ CR-7）。
 *
 * <p>查询登录即可浏览；新增 / 编辑 / 删除 / 状态流转 / 合并限教师与管理员，对象级归属
 * 校验在 {@link KgService} 内完成（教师限本课程 owner，管理员全局）。
 */
@RestController
@RequestMapping("/api/v1/courses/{courseId}/kg")
public class KgController {

    private final KgService kgService;

    public KgController(KgService kgService) {
        this.kgService = kgService;
    }

    // ── 查询 ─────────────────────────────────────────────────────────────────

    @GetMapping("/nodes")
    public ApiResponse<JsonNode> listNodes(@PathVariable Long courseId,
                                           @RequestParam(required = false) String status) {
        return ApiResponse.ok(kgService.listNodes(courseId, status));
    }

    @GetMapping("/relations")
    public ApiResponse<JsonNode> listRelations(@PathVariable Long courseId) {
        return ApiResponse.ok(kgService.listRelations(courseId));
    }

    /**
     * 图谱展示子图：服务端按 overview / chapter / browse 模式返回受限节点与关系。
     * `browse` 为按页浏览，`hasMore` 表示是否有下一页；前端不再拉取全量节点。
     */
    @GetMapping("/subgraph")
    public ApiResponse<JsonNode> subgraph(@PathVariable Long courseId,
                                          @RequestParam(defaultValue = "overview") String mode,
                                          @RequestParam(required = false) String chapter,
                                          @RequestParam(defaultValue = "1") int page,
                                          @RequestParam(defaultValue = "80") int pageSize,
                                          @RequestParam(required = false) String anchor) {
        return ApiResponse.ok(kgService.subgraph(courseId, mode, chapter, page, pageSize, anchor));
    }

    /** 目录树：章 / 节计数 + 每节代表知识点，避免为画树而拉全量节点。 */
    @GetMapping("/catalog")
    public ApiResponse<JsonNode> catalog(@PathVariable Long courseId,
                                         @RequestParam(required = false) String chapter,
                                         @RequestParam(defaultValue = "4") int maxSamples) {
        return ApiResponse.ok(kgService.catalog(courseId, chapter, maxSamples));
    }

    @GetMapping("/suggestions")
    public ApiResponse<JsonNode> suggestions(@PathVariable Long courseId) {
        return ApiResponse.ok(kgService.suggestMerges(courseId));
    }

    // ── 知识点写操作 ───────────────────────────────────────────────────────────

    @PostMapping("/nodes")
    @PreAuthorize("hasAnyRole('ADMIN', 'TEACHER')")
    public ApiResponse<JsonNode> createNode(@PathVariable Long courseId,
                                           @Valid @RequestBody KgNodeCreateRequest request) {
        return ApiResponse.ok(kgService.createNode(courseId, request));
    }

    @PutMapping("/nodes/{name}")
    @PreAuthorize("hasAnyRole('ADMIN', 'TEACHER')")
    public ApiResponse<JsonNode> updateNode(@PathVariable Long courseId,
                                           @PathVariable String name,
                                           @Valid @RequestBody KgNodeUpdateRequest request) {
        return ApiResponse.ok(kgService.updateNode(courseId, name, request));
    }

    @DeleteMapping("/nodes/{name}")
    @PreAuthorize("hasAnyRole('ADMIN', 'TEACHER')")
    public ApiResponse<JsonNode> deleteNode(@PathVariable Long courseId,
                                           @PathVariable String name) {
        return ApiResponse.ok(kgService.deleteNode(courseId, name));
    }

    @PostMapping("/nodes/{name}/status")
    @PreAuthorize("hasAnyRole('ADMIN', 'TEACHER')")
    public ApiResponse<JsonNode> changeStatus(@PathVariable Long courseId,
                                             @PathVariable String name,
                                             @Valid @RequestBody KgStatusRequest request) {
        return ApiResponse.ok(kgService.changeStatus(courseId, name, request));
    }

    @PostMapping("/merge")
    @PreAuthorize("hasAnyRole('ADMIN', 'TEACHER')")
    public ApiResponse<JsonNode> merge(@PathVariable Long courseId,
                                       @Valid @RequestBody KgMergeRequest request) {
        return ApiResponse.ok(kgService.mergeNodes(courseId, request));
    }

    // ── 关系写操作 ─────────────────────────────────────────────────────────────

    @PostMapping("/relations")
    @PreAuthorize("hasAnyRole('ADMIN', 'TEACHER')")
    public ApiResponse<JsonNode> createRelation(@PathVariable Long courseId,
                                                @Valid @RequestBody KgRelationRequest request) {
        return ApiResponse.ok(kgService.createRelation(courseId, request));
    }

    @PutMapping("/relations")
    @PreAuthorize("hasAnyRole('ADMIN', 'TEACHER')")
    public ApiResponse<JsonNode> updateRelation(@PathVariable Long courseId,
                                                @Valid @RequestBody KgRelationRequest request) {
        return ApiResponse.ok(kgService.updateRelation(courseId, request));
    }

    @DeleteMapping("/relations")
    @PreAuthorize("hasAnyRole('ADMIN', 'TEACHER')")
    public ApiResponse<JsonNode> deleteRelation(@PathVariable Long courseId,
                                                @RequestParam String source,
                                                @RequestParam String target) {
        return ApiResponse.ok(kgService.deleteRelation(courseId, source, target));
    }
}
