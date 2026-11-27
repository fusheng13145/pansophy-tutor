-- T6.12 大文件分片上传：会话与分片元数据；文件块本体仍走 StorageService，不落库。
-- 单次上传链路保持不变，分片链路仅用于超过 20MB 的大文件。

CREATE TABLE document_upload_sessions (
  id              BIGINT       NOT NULL AUTO_INCREMENT COMMENT '上传会话ID',
  course_id       BIGINT       NOT NULL COMMENT '归属课程',
  chapter_id      BIGINT       NULL COMMENT '归属章节',
  file_name       VARCHAR(255) NOT NULL COMMENT '原始文件名',
  file_size       BIGINT       NOT NULL COMMENT '文件总字节数',
  file_type       VARCHAR(16)  NOT NULL COMMENT '文件后缀（大写）',
  chunk_size      INT          NOT NULL COMMENT '约定分片大小（字节）',
  total_chunks    INT          NOT NULL COMMENT '分片总数',
  uploaded_chunks INT          NOT NULL DEFAULT 0 COMMENT '已上传分片数',
  status          VARCHAR(16)  NOT NULL DEFAULT 'UPLOADING' COMMENT 'UPLOADING / COMPLETED / ABORTED',
  object_key      VARCHAR(128) NULL COMMENT '合并后文件对象键',
  document_id     BIGINT       NULL COMMENT '合并后文档ID',
  created_by      BIGINT       NOT NULL COMMENT '上传人ID',
  created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_upload_sessions_owner (created_by, status),
  KEY idx_upload_sessions_course (course_id, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='文档分片上传会话';

CREATE TABLE document_upload_chunks (
  id          BIGINT       NOT NULL AUTO_INCREMENT COMMENT '分片ID',
  session_id  BIGINT       NOT NULL COMMENT '上传会话ID',
  chunk_index INT          NOT NULL COMMENT '分片序号（0 起）',
  object_key  VARCHAR(128) NOT NULL COMMENT '分片对象键',
  size        INT          NOT NULL COMMENT '分片字节数',
  created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_upload_chunk (session_id, chunk_index)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='文档分片元数据';
