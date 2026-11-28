package com.pansophy.tutor.kb.controller;

import com.pansophy.tutor.common.ApiResponse;
import com.pansophy.tutor.common.web.PageResult;
import com.pansophy.tutor.kb.dto.DocumentUpdateRequest;
import com.pansophy.tutor.kb.dto.DocumentVersionView;
import com.pansophy.tutor.kb.dto.DocumentView;
import com.pansophy.tutor.kb.dto.UploadSessionCreateRequest;
import com.pansophy.tutor.kb.dto.UploadSessionView;
import com.pansophy.tutor.kb.service.ChunkUploadService;
import com.pansophy.tutor.kb.service.DocumentService;
import com.pansophy.tutor.kg.service.KgService;
import com.pansophy.tutor.security.SecurityUtils;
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
import org.springframework.web.multipart.MultipartFile;

import java.util.List;

/** 知识库文档接口：教师 / 管理员维护，学生只读。 */
@RestController
@RequestMapping("/api/v1/documents")
public class DocumentController {

    private final DocumentService documentService;
    private final ChunkUploadService chunkUploadService;
    private final KgService kgService;

    public DocumentController(DocumentService documentService, ChunkUploadService chunkUploadService,
                              KgService kgService) {
        this.documentService = documentService;
        this.chunkUploadService = chunkUploadService;
        this.kgService = kgService;
    }

    @PostMapping
    @PreAuthorize("hasAnyRole('ADMIN', 'TEACHER')")
    public ApiResponse<DocumentView> upload(@RequestParam("file") MultipartFile file,
                                            @RequestParam("courseId") Long courseId,
                                            @RequestParam(value = "chapterId", required = false) Long chapterId,
                                            @RequestParam(value = "indexOnly", defaultValue = "false") boolean indexOnly) {
        return ApiResponse.ok(documentService.upload(file, courseId, chapterId,
                SecurityUtils.currentUserId(), indexOnly));
    }

    @PostMapping("/uploads")
    @PreAuthorize("hasAnyRole('ADMIN', 'TEACHER')")
    public ApiResponse<UploadSessionView> initUpload(@RequestBody UploadSessionCreateRequest request) {
        return ApiResponse.ok(chunkUploadService.init(request, SecurityUtils.currentUserId()));
    }

    @GetMapping("/uploads")
    @PreAuthorize("hasAnyRole('ADMIN', 'TEACHER')")
    public ApiResponse<List<UploadSessionView>> uploadSessions(
            @RequestParam(required = false) Long courseId,
            @RequestParam(required = false) String status) {
        return ApiResponse.ok(chunkUploadService.list(courseId, status, SecurityUtils.currentUserId()));
    }

    @GetMapping("/uploads/{id}")
    @PreAuthorize("hasAnyRole('ADMIN', 'TEACHER')")
    public ApiResponse<UploadSessionView> uploadSession(@PathVariable Long id) {
        return ApiResponse.ok(chunkUploadService.get(id, SecurityUtils.currentUserId()));
    }

    @PostMapping("/uploads/{id}/chunks/{index}")
    @PreAuthorize("hasAnyRole('ADMIN', 'TEACHER')")
    public ApiResponse<UploadSessionView> uploadChunk(@PathVariable Long id,
                                                      @PathVariable Integer index,
                                                      @RequestParam("file") MultipartFile file) {
        return ApiResponse.ok(chunkUploadService.uploadChunk(id, index, file, SecurityUtils.currentUserId()));
    }

    @PostMapping("/uploads/{id}/complete")
    @PreAuthorize("hasAnyRole('ADMIN', 'TEACHER')")
    public ApiResponse<UploadSessionView> completeUpload(@PathVariable Long id) {
        return ApiResponse.ok(chunkUploadService.complete(id, SecurityUtils.currentUserId()));
    }

    @DeleteMapping("/uploads/{id}")
    @PreAuthorize("hasAnyRole('ADMIN', 'TEACHER')")
    public ApiResponse<UploadSessionView> abortUpload(@PathVariable Long id) {
        return ApiResponse.ok(chunkUploadService.abort(id, SecurityUtils.currentUserId()));
    }

    @GetMapping
    public ApiResponse<PageResult<DocumentView>> list(@RequestParam(required = false) Long courseId,
                                                      @RequestParam(required = false) Long chapterId,
                                                      @RequestParam(required = false) String keyword,
                                                      @RequestParam(defaultValue = "1") int page,
                                                      @RequestParam(defaultValue = "20") int size) {
        return ApiResponse.ok(documentService.list(courseId, chapterId, keyword, page, size));
    }

    @GetMapping("/{id}")
    public ApiResponse<DocumentView> get(@PathVariable Long id) {
        return ApiResponse.ok(documentService.get(id));
    }

    /** 文档—知识点反向回溯（T6.13）：列出该文档为来源的图谱节点。 */
    @GetMapping("/{id}/knowledge-points")
    public ApiResponse<com.fasterxml.jackson.databind.JsonNode> knowledgePoints(@PathVariable Long id) {
        DocumentView document = documentService.get(id);
        return ApiResponse.ok(kgService.nodesByDocument(document.courseId(), document.fileName()));
    }

    @PutMapping("/{id}")
    @PreAuthorize("hasAnyRole('ADMIN', 'TEACHER')")
    public ApiResponse<DocumentView> update(@PathVariable Long id, @RequestBody DocumentUpdateRequest request) {
        return ApiResponse.ok(documentService.update(id, request));
    }

    @DeleteMapping("/{id}")
    @PreAuthorize("hasAnyRole('ADMIN', 'TEACHER')")
    public ApiResponse<Void> delete(@PathVariable Long id) {
        documentService.delete(id);
        return ApiResponse.ok(null);
    }

    @PostMapping("/{id}/versions")
    @PreAuthorize("hasAnyRole('ADMIN', 'TEACHER')")
    public ApiResponse<DocumentView> replace(@PathVariable Long id,
                                            @RequestParam("file") MultipartFile file) {
        return ApiResponse.ok(documentService.replaceContent(id, file, SecurityUtils.currentUserId()));
    }

    @GetMapping("/{id}/versions")
    public ApiResponse<List<DocumentVersionView>> versions(@PathVariable Long id) {
        return ApiResponse.ok(documentService.versionHistory(id));
    }
}
