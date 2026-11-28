package com.pansophy.tutor.kb.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import com.pansophy.tutor.admin.service.OperationLogWriter;
import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;
import com.pansophy.tutor.common.web.PageResult;
import com.pansophy.tutor.course.entity.Course;
import com.pansophy.tutor.course.service.CourseService;
import com.pansophy.tutor.kb.dto.DocumentUpdateRequest;
import com.pansophy.tutor.kb.dto.DocumentVersionView;
import com.pansophy.tutor.kb.dto.DocumentView;
import com.pansophy.tutor.kb.entity.Document;
import com.pansophy.tutor.kb.entity.DocumentChunk;
import com.pansophy.tutor.kb.entity.DocumentVersion;
import com.pansophy.tutor.kb.mapper.DocumentChunkMapper;
import com.pansophy.tutor.kb.mapper.DocumentMapper;
import com.pansophy.tutor.kb.mapper.DocumentVersionMapper;
import com.pansophy.tutor.kb.storage.StorageService;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * 知识库文档管理（KB-1 ~ KB-5）：文档登记、列表筛选、归属更新、内容替换与版本留痕。
 *
 * <p>文件本体走 {@link StorageService}；解析向量化与图谱关联在后续阶段接入，上传 / 替换后
 * 状态为 PENDING。写操作先经课程对象级归属校验，再落审计留痕；历史版本保留文件引用以便回溯，
 * 索引与图谱引用的增量清理见遗留钩子（KB-6 / E-6）。
 */
@Service
public class DocumentService {

    /** 允许的文件类型。 */
    private static final Set<String> ALLOWED_SUFFIXES = Set.of("pdf", "docx", "txt");

    /** 单文件大小上限：20MB（与 multipart 配置同口径，超限返回 413）。 */
    public static final long MAX_FILE_SIZE = 20L * 1024 * 1024;

    /** 分片合并后的文件上限：200MB（分片链路专用，单次上传仍为 20MB）。 */
    public static final long MAX_CHUNKED_FILE_SIZE = 200L * 1024 * 1024;

    private final DocumentMapper documentMapper;
    private final DocumentChunkMapper chunkMapper;
    private final DocumentVersionMapper versionMapper;
    private final StorageService storageService;
    private final CourseService courseService;
    private final OperationLogWriter auditWriter;
    private final DocumentIngestService ingestService;

    public DocumentService(DocumentMapper documentMapper,
                           DocumentChunkMapper chunkMapper,
                           DocumentVersionMapper versionMapper,
                           StorageService storageService,
                           CourseService courseService,
                           OperationLogWriter auditWriter,
                           DocumentIngestService ingestService) {
        this.documentMapper = documentMapper;
        this.chunkMapper = chunkMapper;
        this.versionMapper = versionMapper;
        this.storageService = storageService;
        this.courseService = courseService;
        this.auditWriter = auditWriter;
        this.ingestService = ingestService;
    }

    @Transactional(rollbackFor = Exception.class)
    public DocumentView upload(MultipartFile file, Long courseId, Long chapterId, Long uploaderId) {
        return upload(file, courseId, chapterId, uploaderId, false);
    }

    /**
     * 上传入口；``indexOnly`` 为真时只重建文本索引，不触发图谱抽取，供整本教材分批导入。
     */
    @Transactional(rollbackFor = Exception.class)
    public DocumentView upload(MultipartFile file, Long courseId, Long chapterId, Long uploaderId,
                               boolean indexOnly) {
        Course course = courseService.requireWritableCourse(courseId);
        Long resolvedChapterId = courseService.requireChapterInCourse(courseId, chapterId);
        byte[] content = validateAndRead(file);
        String safeName = prepareFileName(originalFileName(file));
        UploadIntegrity.verifyContainer(safeName, content);
        return persistUpload(course, resolvedChapterId, content, safeName, uploaderId, !indexOnly);
    }

    /**
     * 分片合并后的入库入口（T6.12 / T6.20）：校验类型、200MB 上限与容器魔数后复用单次上传的落库 / 解析编排。
     */
    @Transactional(rollbackFor = Exception.class)
    public DocumentView uploadMerged(byte[] content, String originalName, Long courseId,
                                     Long chapterId, Long uploaderId) {
        Course course = courseService.requireWritableCourse(courseId);
        Long resolvedChapterId = courseService.requireChapterInCourse(courseId, chapterId);
        validateContent(content, MAX_CHUNKED_FILE_SIZE);
        String safeName = prepareFileName(originalName);
        UploadIntegrity.verifyContainer(safeName, content);
        return persistUpload(course, resolvedChapterId, content, safeName, uploaderId, true);
    }

    private DocumentView persistUpload(Course course, Long chapterId, byte[] content,
                                       String originalName, Long uploaderId, boolean graphEnabled) {
        String suffix = UploadIntegrity.suffixOf(originalName);
        String objectKey = storageService.store(originalName, content);

        Document document = new Document();
        document.setCourseId(course.getId());
        document.setChapterId(chapterId);
        document.setTitle(stripExtension(originalName));
        document.setFileName(originalName);
        document.setObjectKey(objectKey);
        document.setFileType(suffix.toUpperCase(Locale.ROOT));
        document.setFileSize((long) content.length);
        document.setVersion(1);
        document.setStatus("PENDING");
        document.setChunkCount(0);
        document.setUploaderId(uploaderId);
        documentMapper.insert(document);

        insertVersion(document, originalName, objectKey, suffix, (long) content.length, uploaderId, true);

        // 落库后同步触发引擎解析 → 向量化 → 图谱入库；状态回写与失败留痕由编排服务负责。
        ingestService.ingest(document, course, content, graphEnabled);

        auditWriter.recordSuccess("KB", "CREATE", "DOCUMENT", String.valueOf(document.getId()),
                "POST /api/v1/documents", "上传文档：" + originalName);
        return DocumentView.from(document);
    }

    public PageResult<DocumentView> list(Long courseId, Long chapterId, String keyword, int pageNum, int size) {
        LambdaQueryWrapper<Document> wrapper = new LambdaQueryWrapper<Document>()
                .eq(courseId != null, Document::getCourseId, courseId)
                .eq(chapterId != null, Document::getChapterId, chapterId)
                .like(keyword != null && !keyword.isBlank(), Document::getTitle, keyword)
                .orderByDesc(Document::getCreatedAt);
        Page<Document> page = documentMapper.selectPage(new Page<>(pageNum, size), wrapper);
        List<DocumentView> records = page.getRecords().stream().map(DocumentView::from).toList();
        return PageResult.of(records, page.getTotal(), pageNum, size);
    }

    public DocumentView get(Long id) {
        return DocumentView.from(requireDocument(id));
    }

    @Transactional(rollbackFor = Exception.class)
    public DocumentView update(Long id, DocumentUpdateRequest request) {
        Document document = requireWritableDocument(id);
        if (request.title() != null && !request.title().isBlank()) {
            document.setTitle(request.title().trim());
        }
        if (request.chapterId() != null) {
            document.setChapterId(courseService.requireChapterInCourse(document.getCourseId(), request.chapterId()));
        }
        documentMapper.updateById(document);
        auditWriter.recordSuccess("KB", "UPDATE", "DOCUMENT", String.valueOf(id),
                "PUT /api/v1/documents/" + id, "更新文档归属与标题：" + document.getTitle());
        return DocumentView.from(document);
    }

    @Transactional(rollbackFor = Exception.class)
    public void delete(Long id) {
        Document document = requireWritableDocument(id);
        Course course = courseService.requireCourseEntity(document.getCourseId());
        // 先清理引擎索引与图谱，引擎不可达时整体失败，避免数据库删了而检索仍召回。
        ingestService.deleteCascade(document, course);
        // 移除文档时同步清理分片元数据；向量索引与图谱引用的重建钩子在检索 / 图谱阶段接入。
        chunkMapper.delete(new LambdaQueryWrapper<DocumentChunk>()
                .eq(DocumentChunk::getDocumentId, id));

        Set<String> objectKeys = new LinkedHashSet<>();
        List<DocumentVersion> versions = versionMapper.selectList(
                new LambdaQueryWrapper<DocumentVersion>().eq(DocumentVersion::getDocumentId, id));
        versions.forEach(version -> objectKeys.add(version.getObjectKey()));
        objectKeys.add(document.getObjectKey());
        objectKeys.forEach(storageService::delete);

        documentMapper.deleteById(id);
        auditWriter.recordSuccess("KB", "DELETE", "DOCUMENT", String.valueOf(id),
                "DELETE /api/v1/documents/" + id, "移除文档：" + document.getTitle());
    }

    /**
     * 替换文档内容（KB-3）：递增版本号，旧版本置为历史，主表切换到新文件态；
     * 旧分片元数据一并清理，文档回到待解析状态。历史版本对象保留以供回溯。
     */
    @Transactional(rollbackFor = Exception.class)
    public DocumentView replaceContent(Long id, MultipartFile file, Long uploaderId) {
        Document document = requireWritableDocument(id);
        Course course = courseService.requireWritableCourse(document.getCourseId());
        byte[] content = validateAndRead(file);

        String originalName = prepareFileName(originalFileName(file));
        UploadIntegrity.verifyContainer(originalName, content);
        String suffix = UploadIntegrity.suffixOf(originalName);
        String objectKey = storageService.store(originalName, content);

        Integer nextVersion = (document.getVersion() == null ? 0 : document.getVersion()) + 1;

        // 旧版本全部置为历史，再写入新的激活版本。
        DocumentVersion inactive = new DocumentVersion();
        inactive.setIsActive(0);
        versionMapper.update(inactive, new LambdaQueryWrapper<DocumentVersion>()
                .eq(DocumentVersion::getDocumentId, id));

        document.setVersion(nextVersion);
        insertVersion(document, originalName, objectKey, suffix, (long) content.length, uploaderId, true);

        document.setFileName(originalName);
        document.setObjectKey(objectKey);
        document.setFileType(suffix.toUpperCase(Locale.ROOT));
        document.setFileSize((long) content.length);
        document.setStatus("PENDING");
        document.setChunkCount(0);
        document.setUploaderId(uploaderId);
        documentMapper.updateById(document);

        chunkMapper.delete(new LambdaQueryWrapper<DocumentChunk>()
                .eq(DocumentChunk::getDocumentId, id));

        // 新内容落库后重新触发引擎入库编排；旧分片已清理，状态回写由编排服务负责。
        ingestService.ingest(document, course, content);

        auditWriter.recordSuccess("KB", "UPDATE", "DOCUMENT", String.valueOf(id),
                "POST /api/v1/documents/" + id + "/versions",
                "替换文档内容，升级至版本 " + nextVersion + "：" + originalName);
        return DocumentView.from(document);
    }

    /** 文档版本历史（版本号降序）。 */
    public List<DocumentVersionView> versionHistory(Long id) {
        requireDocument(id);
        List<DocumentVersion> versions = versionMapper.selectList(
                new LambdaQueryWrapper<DocumentVersion>()
                        .eq(DocumentVersion::getDocumentId, id)
                        .orderByDesc(DocumentVersion::getVersion));
        List<DocumentVersionView> views = new ArrayList<>(versions.size());
        versions.forEach(version -> views.add(DocumentVersionView.from(version)));
        return views;
    }

    // ── 内部辅助 ──────────────────────────────────────────────────────────────

    private Document requireDocument(Long id) {
        Document document = documentMapper.selectById(id);
        if (document == null) {
            throw new BusinessException(ErrorCode.NOT_FOUND, "文档不存在");
        }
        return document;
    }

    /** 取文档并校验当前用户对其所属课程具备维护权限（对象级归属）。 */
    private Document requireWritableDocument(Long id) {
        Document document = requireDocument(id);
        courseService.requireWritableCourse(document.getCourseId());
        return document;
    }

    private void insertVersion(Document document, String fileName, String objectKey, String suffix,
                               Long fileSize, Long uploaderId, boolean active) {
        DocumentVersion version = new DocumentVersion();
        version.setDocumentId(document.getId());
        version.setVersion(document.getVersion());
        version.setFileName(fileName);
        version.setObjectKey(objectKey);
        version.setFileType(suffix.toUpperCase(Locale.ROOT));
        version.setFileSize(fileSize);
        version.setUploaderId(uploaderId);
        version.setIsActive(active ? 1 : 0);
        versionMapper.insert(version);
    }

    private byte[] validateAndRead(MultipartFile file) {
        if (file == null || file.isEmpty()) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "上传文件为空");
        }
        if (file.getSize() > MAX_FILE_SIZE) {
            throw new BusinessException(ErrorCode.PAYLOAD_TOO_LARGE, "文件超过 20MB 上限，请使用分片上传");
        }
        try {
            return file.getBytes();
        } catch (IOException e) {
            throw new BusinessException(ErrorCode.INTERNAL_ERROR, "读取上传文件失败");
        }
    }

    private void validateContent(byte[] content, long maxSize) {
        if (content == null || content.length == 0) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "上传文件为空");
        }
        if (content.length > maxSize) {
            throw new BusinessException(ErrorCode.PAYLOAD_TOO_LARGE,
                    "文件超过 " + (maxSize / 1024 / 1024) + "MB 上限");
        }
    }

    /** 文件名净化 + 扩展名白名单，二者必须一起做：净化决定入库值，白名单决定能否解析。 */
    private String prepareFileName(String originalName) {
        String safeName = UploadIntegrity.sanitizeFileName(originalName);
        String suffix = UploadIntegrity.suffixOf(safeName);
        if (!ALLOWED_SUFFIXES.contains(suffix)) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "仅支持 PDF、DOCX、TXT 格式");
        }
        return safeName;
    }

    private static String originalFileName(MultipartFile file) {
        return file.getOriginalFilename() == null ? "未命名" : file.getOriginalFilename();
    }

    private String stripExtension(String fileName) {
        int dot = fileName.lastIndexOf('.');
        return dot > 0 ? fileName.substring(0, dot) : fileName;
    }
}
