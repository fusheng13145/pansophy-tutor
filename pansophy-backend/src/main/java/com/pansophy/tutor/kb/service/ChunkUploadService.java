package com.pansophy.tutor.kb.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.pansophy.tutor.admin.service.OperationLogWriter;
import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;
import com.pansophy.tutor.course.service.CourseService;
import com.pansophy.tutor.kb.dto.DocumentView;
import com.pansophy.tutor.kb.dto.UploadSessionCreateRequest;
import com.pansophy.tutor.kb.dto.UploadSessionView;
import com.pansophy.tutor.kb.entity.DocumentUploadChunk;
import com.pansophy.tutor.kb.entity.DocumentUploadSession;
import com.pansophy.tutor.kb.mapper.DocumentUploadChunkMapper;
import com.pansophy.tutor.kb.mapper.DocumentUploadSessionMapper;
import com.pansophy.tutor.kb.storage.StorageService;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * 大文件分片上传与断点续传（T6.12 / KB-1）：会话持久化到 DB，分片块走 StorageService。
 * 单次上传链路不受影响；分片链路仅在合并完成后调用 {@link DocumentService#uploadMerged}。
 */
@Service
public class ChunkUploadService {

    private static final int DEFAULT_CHUNK_SIZE = 5 * 1024 * 1024;
    private static final int MIN_CHUNK_SIZE = 1024 * 1024;
    private static final int MAX_CHUNK_SIZE = 10 * 1024 * 1024;
    private static final Set<String> ALLOWED_SUFFIXES = Set.of("pdf", "docx", "txt");

    private final DocumentUploadSessionMapper sessionMapper;
    private final DocumentUploadChunkMapper chunkMapper;
    private final StorageService storageService;
    private final CourseService courseService;
    private final DocumentService documentService;
    private final OperationLogWriter auditWriter;
    private final UploadSessionFailureRecorder failureRecorder;

    public ChunkUploadService(DocumentUploadSessionMapper sessionMapper,
                              DocumentUploadChunkMapper chunkMapper,
                              StorageService storageService,
                              CourseService courseService,
                              DocumentService documentService,
                              OperationLogWriter auditWriter,
                              UploadSessionFailureRecorder failureRecorder) {
        this.sessionMapper = sessionMapper;
        this.chunkMapper = chunkMapper;
        this.storageService = storageService;
        this.courseService = courseService;
        this.documentService = documentService;
        this.auditWriter = auditWriter;
        this.failureRecorder = failureRecorder;
    }

    @Transactional(rollbackFor = Exception.class)
    public UploadSessionView init(UploadSessionCreateRequest request, Long userId) {
        if (request == null || request.fileName() == null || request.fileName().isBlank()) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "文件名不能为空");
        }
        if (request.fileSize() == null || request.fileSize() <= 0
                || request.fileSize() > DocumentService.MAX_CHUNKED_FILE_SIZE) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "文件大小需在 200MB 以内");
        }
        String safeName = UploadIntegrity.sanitizeFileName(request.fileName());
        String suffix = UploadIntegrity.suffixOf(safeName);
        if (!ALLOWED_SUFFIXES.contains(suffix)) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "仅支持 PDF、DOCX、TXT 格式");
        }
        int chunkSize = request.chunkSize() == null ? DEFAULT_CHUNK_SIZE : request.chunkSize();
        if (chunkSize < MIN_CHUNK_SIZE || chunkSize > MAX_CHUNK_SIZE) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "分片大小需在 1MB ~ 10MB 之间");
        }
        courseService.requireWritableCourse(request.courseId());
        Long chapterId = courseService.requireChapterInCourse(request.courseId(), request.chapterId());

        int totalChunks = (int) ((request.fileSize() + chunkSize - 1) / chunkSize);
        DocumentUploadSession session = new DocumentUploadSession();
        session.setCourseId(request.courseId());
        session.setChapterId(chapterId);
        session.setFileName(safeName);
        session.setFileSize(request.fileSize());
        session.setFileType(suffix.toUpperCase(Locale.ROOT));
        session.setChunkSize(chunkSize);
        session.setTotalChunks(totalChunks);
        session.setUploadedChunks(0);
        session.setStatus("UPLOADING");
        session.setCreatedBy(userId);
        sessionMapper.insert(session);

        auditWriter.recordSuccess("KB", "IMPORT", "DOCUMENT_UPLOAD", String.valueOf(session.getId()),
                "POST /api/v1/documents/uploads", "初始化分片上传：" + safeName);
        return view(session);
    }

    public List<UploadSessionView> list(Long courseId, String status, Long userId) {
        List<DocumentUploadSession> sessions = sessionMapper.selectList(
                new LambdaQueryWrapper<DocumentUploadSession>()
                        .eq(DocumentUploadSession::getCreatedBy, userId)
                        .eq(courseId != null, DocumentUploadSession::getCourseId, courseId)
                        .eq(status != null && !status.isBlank(), DocumentUploadSession::getStatus, status)
                        .orderByDesc(DocumentUploadSession::getCreatedAt));
        return sessions.stream().map(this::view).toList();
    }

    public UploadSessionView get(Long sessionId, Long userId) {
        return view(requireOwned(sessionId, userId));
    }

    @Transactional(rollbackFor = Exception.class)
    public UploadSessionView uploadChunk(Long sessionId, Integer chunkIndex, MultipartFile file, Long userId) {
        DocumentUploadSession session = requireOwned(sessionId, userId);
        requireUploading(session);
        if (chunkIndex == null || chunkIndex < 0 || chunkIndex >= session.getTotalChunks()) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "分片序号越界");
        }
        if (file == null || file.isEmpty()) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "分片内容为空");
        }
        long expected = expectedChunkSize(session, chunkIndex);
        if (file.getSize() != expected) {
            throw new BusinessException(ErrorCode.BAD_REQUEST,
                    "分片 " + chunkIndex + " 大小应为 " + expected + " 字节");
        }

        byte[] content;
        try {
            content = file.getBytes();
        } catch (IOException e) {
            throw new BusinessException(ErrorCode.INTERNAL_ERROR, "读取分片失败");
        }
        String objectKey = storageService.store("chunk-" + chunkIndex, content);
        String digest = UploadIntegrity.sha256(content);

        DocumentUploadChunk existing = chunkMapper.selectOne(
                new LambdaQueryWrapper<DocumentUploadChunk>()
                        .eq(DocumentUploadChunk::getSessionId, sessionId)
                        .eq(DocumentUploadChunk::getChunkIndex, chunkIndex));
        try {
            if (existing == null) {
                DocumentUploadChunk chunk = new DocumentUploadChunk();
                chunk.setSessionId(sessionId);
                chunk.setChunkIndex(chunkIndex);
                chunk.setObjectKey(objectKey);
                chunk.setSize(content.length);
                chunk.setDigest(digest);
                chunkMapper.insert(chunk);
            } else {
                String oldKey = existing.getObjectKey();
                existing.setObjectKey(objectKey);
                existing.setSize(content.length);
                existing.setDigest(digest);
                chunkMapper.updateById(existing);
                storageService.delete(oldKey);
            }
        } catch (RuntimeException e) {
            storageService.delete(objectKey);
            throw e;
        }

        session.setUploadedChunks(Math.toIntExact(chunkMapper.selectCount(
                new LambdaQueryWrapper<DocumentUploadChunk>()
                        .eq(DocumentUploadChunk::getSessionId, sessionId))));
        sessionMapper.updateById(session);
        return view(session);
    }

    @Transactional(rollbackFor = Exception.class)
    public UploadSessionView complete(Long sessionId, Long userId) {
        DocumentUploadSession session = requireOwned(sessionId, userId);
        requireUploading(session);

        List<DocumentUploadChunk> chunks = chunksOf(sessionId);
        if (chunks.size() != session.getTotalChunks()) {
            throw new BusinessException(ErrorCode.CONFLICT, "分片未全部上传，不能合并");
        }
        for (int i = 0; i < chunks.size(); i++) {
            DocumentUploadChunk chunk = chunks.get(i);
            if (chunk.getChunkIndex() != i) {
                throw new BusinessException(ErrorCode.CONFLICT, "分片序号不连续，缺少分片 " + i);
            }
            if (chunk.getSize() == null || chunk.getSize() != expectedChunkSize(session, i)) {
                throw new BusinessException(ErrorCode.CONFLICT, "分片 " + i + " 大小不符，请重新上传");
            }
        }

        byte[] merged;
        try {
            merged = mergeChunks(session, chunks);
            if (merged.length != session.getFileSize()) {
                throw new BusinessException(ErrorCode.CONFLICT, "合并后文件大小与声明不一致");
            }
        } catch (BusinessException e) {
            markFailed(session, e.getMessage());
            throw e;
        }
        // 合并总摘要：既是本次上传的完整性凭据，也是"最终入库内容"与分片链路的对账依据
        session.setMergedDigest(UploadIntegrity.sha256(merged));

        DocumentView document;
        try {
            document = documentService.uploadMerged(
                    merged, session.getFileName(), session.getCourseId(), session.getChapterId(), userId);
        } catch (BusinessException e) {
            // 类型 / 魔数 / 大小校验失败：会话直接置 FAILED，避免同一会话被反复用坏内容重试
            markFailed(session, e.getMessage());
            throw e;
        }

        session.setStatus("COMPLETED");
        session.setDocumentId(document.id());
        session.setUploadedChunks(session.getTotalChunks());
        sessionMapper.updateById(session);
        cleanupChunks(sessionId, chunks);

        auditWriter.recordSuccess("KB", "CREATE", "DOCUMENT", String.valueOf(document.id()),
                "POST /api/v1/documents/uploads/" + sessionId + "/complete",
                "分片合并入库：" + session.getFileName());
        return view(session);
    }

    @Transactional(rollbackFor = Exception.class)
    public UploadSessionView abort(Long sessionId, Long userId) {
        DocumentUploadSession session = requireOwned(sessionId, userId);
        if ("COMPLETED".equals(session.getStatus())) {
            throw new BusinessException(ErrorCode.CONFLICT, "已完成的上传不能取消");
        }
        List<DocumentUploadChunk> chunks = chunksOf(sessionId);
        cleanupChunks(sessionId, chunks);
        session.setStatus("ABORTED");
        session.setUploadedChunks(0);
        sessionMapper.updateById(session);
        auditWriter.recordSuccess("KB", "DELETE", "DOCUMENT_UPLOAD", String.valueOf(sessionId),
                "DELETE /api/v1/documents/uploads/" + sessionId, "取消分片上传：" + session.getFileName());
        return view(session);
    }

    private byte[] mergeChunks(DocumentUploadSession session, List<DocumentUploadChunk> chunks) {
        byte[] merged = new byte[Math.toIntExact(session.getFileSize())];
        int offset = 0;
        for (DocumentUploadChunk chunk : chunks) {
            byte[] part = storageService.load(chunk.getObjectKey());
            if (part.length != chunk.getSize()) {
                throw new BusinessException(ErrorCode.CONFLICT, "分片对象大小不符，请重新上传 " + chunk.getChunkIndex());
            }
            // 分片摘要复核：存储内容与上传时不一致（篡改 / 对象错位）时拒绝合并，不把坏内容送进解析器
            if (chunk.getDigest() != null && !chunk.getDigest().equalsIgnoreCase(UploadIntegrity.sha256(part))) {
                throw new BusinessException(ErrorCode.CONFLICT, "分片 " + chunk.getChunkIndex() + " 摘要不符，请重新上传");
            }
            System.arraycopy(part, 0, merged, offset, part.length);
            offset += part.length;
        }
        return merged;
    }

    /** 合并链路校验失败：会话置 FAILED 并留失败审计（独立事务提交，不随本事务回滚）。 */
    private void markFailed(DocumentUploadSession session, String reason) {
        failureRecorder.markFailed(session, reason);
    }

    private void cleanupChunks(Long sessionId, List<DocumentUploadChunk> chunks) {
        for (DocumentUploadChunk chunk : chunks) {
            try {
                storageService.delete(chunk.getObjectKey());
            } catch (RuntimeException ignored) {
                // 清理失败不阻断已完成的合并；残留对象可由后续巡检清理。
            }
        }
        chunkMapper.delete(new LambdaQueryWrapper<DocumentUploadChunk>()
                .eq(DocumentUploadChunk::getSessionId, sessionId));
    }

    private List<DocumentUploadChunk> chunksOf(Long sessionId) {
        return chunkMapper.selectList(new LambdaQueryWrapper<DocumentUploadChunk>()
                .eq(DocumentUploadChunk::getSessionId, sessionId)
                .orderByAsc(DocumentUploadChunk::getChunkIndex));
    }

    private UploadSessionView view(DocumentUploadSession session) {
        List<Integer> indexes = chunksOf(session.getId()).stream()
                .map(DocumentUploadChunk::getChunkIndex)
                .toList();
        return UploadSessionView.from(session, indexes);
    }

    private DocumentUploadSession requireOwned(Long sessionId, Long userId) {
        DocumentUploadSession session = sessionMapper.selectById(sessionId);
        if (session == null) {
            throw new BusinessException(ErrorCode.NOT_FOUND, "上传会话不存在");
        }
        if (!session.getCreatedBy().equals(userId)) {
            throw new BusinessException(ErrorCode.FORBIDDEN, "无权操作该上传会话");
        }
        return session;
    }

    private void requireUploading(DocumentUploadSession session) {
        if (!"UPLOADING".equals(session.getStatus())) {
            throw new BusinessException(ErrorCode.CONFLICT, "上传会话状态为 " + session.getStatus() + "，不可继续");
        }
    }

    private long expectedChunkSize(DocumentUploadSession session, int index) {
        if (index < session.getTotalChunks() - 1) {
            return session.getChunkSize();
        }
        return session.getFileSize() - (long) session.getChunkSize() * (session.getTotalChunks() - 1);
    }
}
