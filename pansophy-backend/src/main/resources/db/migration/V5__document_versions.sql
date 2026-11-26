-- 文档版本留痕（KB-3 / KB-4）：每次内容替换递增版本，历史版本保留文件引用以便回溯；
-- documents 主表冗余当前版本的文件态，列表展示免关联。当前激活版本 is_active=1。

CREATE TABLE document_versions (
  id          BIGINT       NOT NULL AUTO_INCREMENT COMMENT '版本记录ID，主键自增',
  document_id BIGINT       NOT NULL COMMENT '所属文档ID',
  version     INT          NOT NULL COMMENT '版本号，从 1 开始递增',
  file_name   VARCHAR(255) NOT NULL COMMENT '该版本原始文件名',
  object_key  VARCHAR(500) NOT NULL COMMENT '该版本对象存储（MinIO）键',
  file_type   VARCHAR(20)  NULL COMMENT '文件类型：PDF / DOCX / TXT',
  file_size   BIGINT       NULL COMMENT '文件大小（字节）',
  uploader_id BIGINT       NULL COMMENT '该版本上传者ID',
  is_active   TINYINT      NOT NULL DEFAULT 1 COMMENT '是否当前激活版本：0-历史，1-当前',
  created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '版本上传时间',
  PRIMARY KEY (id),
  UNIQUE KEY uk_doc_versions_doc_version (document_id, version),
  KEY idx_doc_versions_document (document_id),
  CONSTRAINT fk_doc_versions_doc FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
  CONSTRAINT fk_doc_versions_uploader FOREIGN KEY (uploader_id) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='文档版本历史表';
