-- T6.20 上传完整性：分片摘要与合并总摘要落元数据，用于比对"存储内容是否仍与上传时一致"。
-- 单次上传（≤20MB）无会话行，摘要由入库校验直接计算，不落此表。

ALTER TABLE document_upload_chunks
  ADD COLUMN digest CHAR(64) NULL COMMENT '分片 SHA-256（上传时计算，合并前复核）' AFTER size;

ALTER TABLE document_upload_sessions
  ADD COLUMN merged_digest CHAR(64) NULL COMMENT '合并后文件 SHA-256' AFTER object_key,
  MODIFY COLUMN status VARCHAR(16) NOT NULL DEFAULT 'UPLOADING'
    COMMENT 'UPLOADING / COMPLETED / ABORTED / FAILED';
