-- D3 缺陷收敛：审计表 method 列扩宽。
-- 口径：method 存“HTTP 方法 + 路径简述”（如 POST /api/v1/ingest），原 VARCHAR(10) 仅够方法名，
-- 长路径简述触发 Data truncation 导致审计写入失败。扩到 VARCHAR(64) 容纳方法与路径。

ALTER TABLE operation_logs
  MODIFY COLUMN method VARCHAR(64) NULL COMMENT '请求方法与路径简述（如 POST /api/v1/ingest）';
