package com.pansophy.tutor.kb.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;
import com.pansophy.tutor.common.web.PageResult;
import com.pansophy.tutor.kb.dto.DocumentUpdateRequest;
import com.pansophy.tutor.kb.dto.DocumentView;
import com.pansophy.tutor.kb.entity.Document;
import com.pansophy.tutor.kb.mapper.DocumentChunkMapper;
import com.pansophy.tutor.kb.mapper.DocumentMapper;
import com.pansophy.tutor.kb.storage.StorageService;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * 知识库文档管理（KB-1 ~ KB-5）：文档登记、列表筛选、归属更新与移除。
 * 文件本体走 {@link StorageService}；解析向量化与图谱关联在后续阶段接入，上传后状态为 PENDING。
 */
@Service
public class DocumentService {

    /** 首版允许的文件类型。 */
    private static final Set<String> ALLOWED_SUFFIXES = Set.of("pdf", "docx", "txt");

    /** 单文件大小上限：20MB。 */
    private static final long MAX_FILE_SIZE = 20L * 1024 * 1024;

    private final DocumentMapper documentMapper;
    private final DocumentChunkMapper chunkMapper;
    private final StorageService storageService;

    public DocumentService(DocumentMapper documentMapper,
                           DocumentChunkMapper chunkMapper,
                           StorageService storageService) {
        this.documentMapper = documentMapper;
        this.chunkMapper = chunkMapper;
        this.storageService = storageService;
    }

    public DocumentView upload(MultipartFile file, Long courseId, Long chapterId, Long uploaderId) {
        if (file == null || file.isEmpty()) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "上传文件为空");
        }
        if (file.getSize() > MAX_FILE_SIZE) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "文件超过 20MB 上限");
        }
        String originalName = file.getOriginalFilename() == null ? "未命名" : file.getOriginalFilename();
        String suffix = suffixOf(originalName);
        if (!ALLOWED_SUFFIXES.contains(suffix)) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "仅支持 PDF、DOCX、TXT 格式");
        }

        byte[] content;
        try {
            content = file.getBytes();
        } catch (IOException e) {
            throw new BusinessException(ErrorCode.INTERNAL_ERROR, "读取上传文件失败");
        }

        String objectKey = storageService.store(originalName, content);

        Document document = new Document();
        document.setCourseId(courseId);
        document.setChapterId(chapterId);
        document.setTitle(stripExtension(originalName));
        document.setFileName(originalName);
        document.setObjectKey(objectKey);
        document.setFileType(suffix.toUpperCase(Locale.ROOT));
        document.setFileSize(file.getSize());
        document.setVersion(1);
        document.setStatus("PENDING");
        document.setChunkCount(0);
        document.setUploaderId(uploaderId);
        documentMapper.insert(document);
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

    public DocumentView update(Long id, DocumentUpdateRequest request) {
        Document document = requireDocument(id);
        if (request.title() != null && !request.title().isBlank()) {
            document.setTitle(request.title().trim());
        }
        if (request.chapterId() != null) {
            document.setChapterId(request.chapterId());
        }
        documentMapper.updateById(document);
        return DocumentView.from(document);
    }

    public void delete(Long id) {
        Document document = requireDocument(id);
        // 移除文档时同步清理分片元数据；向量索引与图谱引用的重建钩子在检索 / 图谱阶段接入。
        chunkMapper.delete(new LambdaQueryWrapper<com.pansophy.tutor.kb.entity.DocumentChunk>()
                .eq(com.pansophy.tutor.kb.entity.DocumentChunk::getDocumentId, id));
        storageService.delete(document.getObjectKey());
        documentMapper.deleteById(id);
    }

    /** 解析完成回调（预留）：由后续引擎 ingest 链路在分块完成后回填分片数量与状态。 */
    public void markParsed(Long documentId, int chunkCount) {
        Document document = requireDocument(documentId);
        document.setChunkCount(chunkCount);
        document.setStatus("READY");
        documentMapper.updateById(document);
    }

    private Document requireDocument(Long id) {
        Document document = documentMapper.selectById(id);
        if (document == null) {
            throw new BusinessException(ErrorCode.NOT_FOUND, "文档不存在");
        }
        return document;
    }

    private String suffixOf(String fileName) {
        int dot = fileName.lastIndexOf('.');
        if (dot < 0) {
            return "";
        }
        return fileName.substring(dot + 1).toLowerCase(Locale.ROOT);
    }

    private String stripExtension(String fileName) {
        int dot = fileName.lastIndexOf('.');
        return dot > 0 ? fileName.substring(0, dot) : fileName;
    }
}
