package com.pansophy.tutor.kb.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.fasterxml.jackson.databind.JsonNode;
import com.pansophy.tutor.admin.service.OperationLogWriter;
import com.pansophy.tutor.course.entity.Course;
import com.pansophy.tutor.engine.EngineClient;
import com.pansophy.tutor.engine.EngineEnvelope;
import com.pansophy.tutor.kb.entity.Document;
import com.pansophy.tutor.kb.entity.DocumentChunk;
import com.pansophy.tutor.kb.mapper.DocumentChunkMapper;
import com.pansophy.tutor.kb.mapper.DocumentMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 文档入库编排触发（M7 前置）：文档落库后同步调用引擎 ingest 链路
 * （解析分块 → 向量化灌入索引 → 图谱候选抽取入库），并回写处理状态与分片元数据。
 *
 * <p>口径：
 * <ul>
 *   <li>文本索引成功即标 {@code READY} 并回填分片数；图谱段降级由引擎标注，不阻断文本检索；</li>
 *   <li>引擎不可达、拒绝或解析失败时回写 {@code FAILED} 并留审计，不伪装成功；异常不在此上抛，
 *       文档记录保留为失败态以便追溯，后续可经"重新解析"重试；</li>
 *   <li>分片正文与章节归属落 {@code document_chunks}；向量引用可重建，不承载向量主数据。</li>
 * </ul>
 */
@Service
public class DocumentIngestService {

    private static final Logger log = LoggerFactory.getLogger(DocumentIngestService.class);
    private static final String INGEST_PATH = "/api/v1/ingest";

    private final EngineClient engineClient;
    private final DocumentMapper documentMapper;
    private final DocumentChunkMapper chunkMapper;
    private final OperationLogWriter auditWriter;

    public DocumentIngestService(EngineClient engineClient,
                                 DocumentMapper documentMapper,
                                 DocumentChunkMapper chunkMapper,
                                 OperationLogWriter auditWriter) {
        this.engineClient = engineClient;
        this.documentMapper = documentMapper;
        this.chunkMapper = chunkMapper;
        this.auditWriter = auditWriter;
    }

    /**
     * 触发引擎入库并回写状态。失败时文档置为 {@code FAILED}，不向上抛出。
     *
     * @param document 已落库的文档实体（含归属与文件名）
     * @param course   所属课程实体（取编号作为图谱 / 索引 course_ref）
     * @param content  文档字节
     */
    public void ingest(Document document, Course course, byte[] content) {
        ingest(document, course, content, true);
    }

    /**
     * 触发引擎入库并回写状态；``graphEnabled=false`` 时只重建文本索引（``index_only``），
     * 供整本教材分批导入，避免一次性同步抽图超时。
     */
    public void ingest(Document document, Course course, byte[] content, boolean graphEnabled) {
        Map<String, Object> form = new LinkedHashMap<>();
        form.put("course_ref", course.getCode());
        form.put("course_id", document.getCourseId());
        form.put("file_type", document.getFileType() == null ? "" : document.getFileType().toLowerCase());
        form.put("index_only", !graphEnabled);
        if (document.getChapterId() != null) {
            form.put("chapter_id", document.getChapterId());
            form.put("chapter_ref", "chapter:" + document.getChapterId());
        }

        try {
            EngineEnvelope envelope = engineClient.postMultipart(
                    INGEST_PATH, content, document.getFileName(), form);
            JsonNode data = envelope.data() == null ? null : envelope.data();
            int chunkCount = data == null ? 0 : data.path("chunk_count").asInt(0);

            persistChunks(document, data);
            document.setChunkCount(chunkCount);
            document.setStatus("READY");
            documentMapper.updateById(document);

            auditWriter.recordSuccess("KB", "IMPORT", "DOCUMENT", String.valueOf(document.getId()),
                    "POST /api/v1/ingest", "文档入库解析完成：" + document.getFileName());
        } catch (RuntimeException e) {
            markFailed(document, e);
        }
    }

    /** 按引擎回传的分块明细重建分片元数据。 */
    private void persistChunks(Document document, JsonNode data) {
        chunkMapper.delete(new LambdaQueryWrapper<DocumentChunk>()
                .eq(DocumentChunk::getDocumentId, document.getId()));
        if (data == null) {
            return;
        }
        JsonNode chunks = data.path("chunks");
        if (!chunks.isArray()) {
            return;
        }
        for (JsonNode chunkNode : chunks) {
            String section = chunkNode.path("section").asText("");
            DocumentChunk chunk = new DocumentChunk();
            chunk.setDocumentId(document.getId());
            chunk.setChapterId(document.getChapterId());
            chunk.setChunkIndex(chunkNode.path("index").asInt());
            chunk.setContent(chunkNode.path("content").asText(""));
            chunk.setSourceRef(document.getFileName()
                    + (section.isBlank() ? "" : "#" + section));
            chunkMapper.insert(chunk);
        }
    }

    /** 删除前清理引擎侧索引与图谱；失败时上抛，避免数据库删了而检索仍召回残留内容。 */
    public void deleteCascade(Document document, Course course) {
        // 交给 RestClient 统一编码；预先 URLEncoder 会被二次编码，引擎收到字面 "%E8..." 而无从匹配。
        engineClient.delete(INGEST_PATH + "/documents?doc_name=" + document.getFileName()
                + "&course_ref=" + course.getCode());
    }

    /** 回写失败态并留审计；失败原因不回显给前端，仅落库与日志。 */
    private void markFailed(Document document, RuntimeException e) {
        log.warn("文档入库解析失败 documentId={}：{}", document.getId(), e.getMessage());
        document.setStatus("FAILED");
        document.setChunkCount(0);
        documentMapper.updateById(document);
        auditWriter.recordFailure("KB", "IMPORT", "DOCUMENT", String.valueOf(document.getId()),
                "POST /api/v1/ingest", "文档入库解析失败：" + document.getFileName(), e.getMessage());
    }
}
