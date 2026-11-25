-- ====================================================================
-- V1：首版基础表结构（业务 / 课程元数据 / 用户权限 / 审计）
-- --------------------------------------------------------------------
-- 口径：
--   * 图谱主数据（知识点实体、关系）持久化在 Neo4j，由 AI 引擎经 Bolt 访问，
--     本库不承载图谱主数据；此处仅存业务与课程元数据、会话、路径状态与审计留痕。
--   * 单租户首版：角色固定为 STUDENT / TEACHER / ADMIN，存于 users.role；
--     二期教务模块（作业 / 考试 / 成绩 / 讨论 / 错题 / 看板）不在本迁移范围。
--   * 日志类表（登录 / 操作 / AI 用量）不建物理外键，保证历史留痕不随用户删除丢失。
-- ====================================================================

-- ── 账号与权限 ──────────────────────────────────────────────────────

CREATE TABLE users (
  id            BIGINT       NOT NULL AUTO_INCREMENT COMMENT '用户ID，主键自增',
  username      VARCHAR(100) NOT NULL COMMENT '登录账号，唯一',
  password_hash VARCHAR(255) NOT NULL COMMENT '密码摘要（BCrypt），不存明文',
  nickname      VARCHAR(100) NULL COMMENT '昵称 / 姓名',
  role          VARCHAR(20)  NOT NULL DEFAULT 'STUDENT' COMMENT '角色：STUDENT-学生，TEACHER-教师，ADMIN-管理员',
  status        VARCHAR(20)  NOT NULL DEFAULT 'ACTIVE' COMMENT '账户状态：ACTIVE-启用，DISABLED-禁用',
  avatar_url    VARCHAR(500) NULL COMMENT '头像地址',
  last_login_at DATETIME     NULL COMMENT '最近登录时间',
  created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  updated_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (id),
  UNIQUE KEY uk_users_username (username),
  KEY idx_users_role (role)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='用户表';

CREATE TABLE user_sessions (
  id             BIGINT      NOT NULL AUTO_INCREMENT COMMENT '会话ID，主键自增',
  user_id        BIGINT      NOT NULL COMMENT '所属用户ID',
  session_uid    VARCHAR(64) NOT NULL COMMENT '会话标识（JWT jti），唯一',
  token_hash     VARCHAR(255) NULL COMMENT '令牌摘要，便于吊销比对',
  device         VARCHAR(200) NULL COMMENT '设备 / 客户端名称',
  ip_address     VARCHAR(64)  NULL COMMENT '登录 IP',
  user_agent     VARCHAR(500) NULL COMMENT 'User-Agent',
  status         VARCHAR(20)  NOT NULL DEFAULT 'ACTIVE' COMMENT '状态：ACTIVE-有效，REVOKED-已吊销',
  expires_at     DATETIME     NOT NULL COMMENT '会话过期时间',
  last_activity_at DATETIME   NULL COMMENT '最近活跃时间',
  created_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (id),
  UNIQUE KEY uk_user_sessions_uid (session_uid),
  KEY idx_user_sessions_user_id (user_id),
  CONSTRAINT fk_user_sessions_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='用户会话表（支持强制失效）';

CREATE TABLE login_logs (
  id            BIGINT       NOT NULL AUTO_INCREMENT COMMENT '日志ID，主键自增',
  user_id       BIGINT       NULL COMMENT '用户ID（登录成功时不为空）',
  username      VARCHAR(100) NULL COMMENT '尝试登录的账号',
  login_status  VARCHAR(20)  NOT NULL COMMENT '结果：SUCCESS-成功，FAILURE-失败',
  ip_address    VARCHAR(64)  NULL COMMENT '来源 IP',
  user_agent    VARCHAR(500) NULL COMMENT 'User-Agent',
  failure_reason VARCHAR(500) NULL COMMENT '失败原因（截断）',
  created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '登录时间',
  PRIMARY KEY (id),
  KEY idx_login_logs_user_id (user_id),
  KEY idx_login_logs_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='登录日志表';

-- ── 课程与知识库 ────────────────────────────────────────────────────

CREATE TABLE courses (
  id          BIGINT       NOT NULL AUTO_INCREMENT COMMENT '课程ID，主键自增',
  name        VARCHAR(255) NOT NULL COMMENT '课程名称',
  code        VARCHAR(50)  NOT NULL COMMENT '课程编号，唯一',
  description TEXT         NULL COMMENT '课程描述',
  owner_id    BIGINT       NULL COMMENT '授课教师ID',
  status      VARCHAR(20)  NOT NULL DEFAULT 'ACTIVE' COMMENT '状态：ACTIVE-进行中，INACTIVE-已结课',
  created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  updated_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (id),
  UNIQUE KEY uk_courses_code (code),
  KEY idx_courses_owner_id (owner_id),
  CONSTRAINT fk_courses_owner FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='课程表';

CREATE TABLE chapters (
  id          BIGINT       NOT NULL AUTO_INCREMENT COMMENT '章节ID，主键自增',
  course_id   BIGINT       NOT NULL COMMENT '所属课程ID',
  parent_id   BIGINT       NULL COMMENT '父章节ID（顶级为空）',
  title       VARCHAR(255) NOT NULL COMMENT '章节标题',
  order_index INT          NOT NULL DEFAULT 0 COMMENT '排序序号',
  created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  updated_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (id),
  KEY idx_chapters_course_id (course_id),
  KEY idx_chapters_parent_id (parent_id),
  CONSTRAINT fk_chapters_course FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE,
  CONSTRAINT fk_chapters_parent FOREIGN KEY (parent_id) REFERENCES chapters(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='课程章节表';

CREATE TABLE documents (
  id          BIGINT       NOT NULL AUTO_INCREMENT COMMENT '文档ID，主键自增',
  course_id   BIGINT       NOT NULL COMMENT '所属课程ID',
  chapter_id  BIGINT       NULL COMMENT '归属章节ID',
  title       VARCHAR(255) NOT NULL COMMENT '文档标题',
  file_name   VARCHAR(255) NOT NULL COMMENT '原始文件名',
  object_key  VARCHAR(500) NOT NULL COMMENT '对象存储（MinIO）键',
  file_type   VARCHAR(20)  NULL COMMENT '文件类型：PDF / DOCX / TXT',
  file_size   BIGINT       NULL COMMENT '文件大小（字节）',
  version     INT          NOT NULL DEFAULT 1 COMMENT '版本号',
  uploader_id BIGINT       NULL COMMENT '上传者ID',
  status      VARCHAR(20)  NOT NULL DEFAULT 'PENDING' COMMENT '处理状态：PENDING-待解析，PARSED-已解析，READY-可用，FAILED-解析失败',
  chunk_count INT          NOT NULL DEFAULT 0 COMMENT '分片数量',
  created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '上传时间',
  updated_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (id),
  KEY idx_documents_course_id (course_id),
  KEY idx_documents_chapter_id (chapter_id),
  KEY idx_documents_uploader_id (uploader_id),
  CONSTRAINT fk_documents_course FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE,
  CONSTRAINT fk_documents_chapter FOREIGN KEY (chapter_id) REFERENCES chapters(id) ON DELETE SET NULL,
  CONSTRAINT fk_documents_uploader FOREIGN KEY (uploader_id) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='知识库文档表';

CREATE TABLE document_chunks (
  id           BIGINT       NOT NULL AUTO_INCREMENT COMMENT '分片ID，主键自增',
  document_id  BIGINT       NOT NULL COMMENT '所属文档ID',
  chapter_id   BIGINT       NULL COMMENT '归属章节ID',
  chunk_index  INT          NOT NULL COMMENT '分片序号（从 0 开始）',
  content      TEXT         NOT NULL COMMENT '分片正文',
  source_ref   VARCHAR(255) NULL COMMENT '出处定位（章节 / 页码等）',
  vector_ref   VARCHAR(255) NULL COMMENT '本地向量索引定位引用（索引可重建）',
  created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (id),
  KEY idx_chunks_document_id (document_id),
  CONSTRAINT fk_chunks_document FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
  CONSTRAINT fk_chunks_chapter FOREIGN KEY (chapter_id) REFERENCES chapters(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='文档分片表（向量存本地索引，本表存元数据与出处）';

-- ── 问答与会话 ───────────────────────────────────────────────────────

CREATE TABLE chat_sessions (
  id           BIGINT       NOT NULL AUTO_INCREMENT COMMENT '会话ID，主键自增',
  session_uid  VARCHAR(64)  NOT NULL COMMENT '业务会话ID（UUID），唯一',
  user_id      BIGINT       NOT NULL COMMENT '所属用户ID',
  course_id    BIGINT       NULL COMMENT '关联课程ID（空表示通识问答）',
  title        VARCHAR(255) NOT NULL DEFAULT '' COMMENT '会话标题',
  message_count INT         NOT NULL DEFAULT 0 COMMENT '消息条数',
  deleted      TINYINT   NOT NULL DEFAULT 0 COMMENT '逻辑删除：0-未删，1-已删',
  created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  updated_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (id),
  UNIQUE KEY uk_chat_sessions_uid (session_uid),
  KEY idx_chat_sessions_user_id (user_id),
  KEY idx_chat_sessions_course_id (course_id),
  CONSTRAINT fk_chat_sessions_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_chat_sessions_course FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='AI 问答会话表';

CREATE TABLE chat_messages (
  id           BIGINT       NOT NULL AUTO_INCREMENT COMMENT '消息ID，主键自增',
  session_uid  VARCHAR(64)  NOT NULL COMMENT '所属会话业务ID',
  role         VARCHAR(16)  NOT NULL COMMENT '角色：user-用户，assistant-助教',
  content      TEXT         NULL COMMENT '消息内容',
  sources      JSON         NULL COMMENT '溯源来源列表（文档 / 章节 / 知识点 / 依据片段）',
  model        VARCHAR(100) NULL COMMENT '生成所用模型标识',
  deleted      TINYINT   NOT NULL DEFAULT 0 COMMENT '逻辑删除：0-未删，1-已删',
  created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (id),
  KEY idx_messages_session_uid (session_uid)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='AI 问答消息表';

-- ── 学习路径（状态留存；图谱节点引用 Neo4j 标识）─────────────────────

CREATE TABLE learning_paths (
  id           BIGINT       NOT NULL AUTO_INCREMENT COMMENT '路径ID，主键自增',
  path_uid     VARCHAR(64)  NOT NULL COMMENT '业务路径ID（UUID），唯一',
  user_id      BIGINT       NOT NULL COMMENT '所属学生ID',
  course_id    BIGINT       NULL COMMENT '关联课程ID',
  target_ref   VARCHAR(128) NULL COMMENT '目标知识点标识（Neo4j 节点引用）',
  title        VARCHAR(255) NULL COMMENT '路径标题',
  status       VARCHAR(20)  NOT NULL DEFAULT 'IN_PROGRESS' COMMENT '状态：IN_PROGRESS-进行中，COMPLETED-已完成，ABANDONED-已放弃',
  created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  updated_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (id),
  UNIQUE KEY uk_learning_paths_uid (path_uid),
  KEY idx_paths_user_id (user_id),
  KEY idx_paths_course_id (course_id),
  CONSTRAINT fk_paths_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_paths_course FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='学习路径表';

CREATE TABLE learning_path_nodes (
  id           BIGINT       NOT NULL AUTO_INCREMENT COMMENT '路径节点ID，主键自增',
  path_id      BIGINT       NOT NULL COMMENT '所属路径ID',
  node_ref     VARCHAR(128) NOT NULL COMMENT '知识点标识（Neo4j 节点引用）',
  order_index  INT          NOT NULL DEFAULT 0 COMMENT '路径顺序（由基础到进阶）',
  status       VARCHAR(20)  NOT NULL DEFAULT 'NOT_STARTED' COMMENT '学习状态：NOT_STARTED-未学，LEARNING-进行中，LEARNED-已学',
  created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  updated_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (id),
  KEY idx_path_nodes_path_id (path_id),
  CONSTRAINT fk_path_nodes_path FOREIGN KEY (path_id) REFERENCES learning_paths(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='学习路径节点表';

-- ── 审计、用量与系统配置 ────────────────────────────────────────────

CREATE TABLE operation_logs (
  id          BIGINT       NOT NULL AUTO_INCREMENT COMMENT '日志ID，主键自增',
  user_id     BIGINT       NULL COMMENT '操作人ID',
  username    VARCHAR(64)  NULL COMMENT '操作人账号（冗余留痕）',
  module      VARCHAR(64)  NULL COMMENT '功能模块',
  action      VARCHAR(32)  NULL COMMENT '操作类型：CREATE / UPDATE / DELETE / STATE_CHANGE / IMPORT / EXPORT / EXECUTE',
  target      VARCHAR(255) NULL COMMENT '操作目标描述',
  target_id   VARCHAR(64)  NULL COMMENT '目标对象ID',
  ip          VARCHAR(64)  NULL COMMENT '来源 IP',
  user_agent  VARCHAR(512) NULL COMMENT 'User-Agent',
  method      VARCHAR(10)  NULL COMMENT 'HTTP 方法',
  params      TEXT         NULL COMMENT '请求参数（JSON 截断，不含敏感信息）',
  duration_ms BIGINT       NULL COMMENT '执行耗时（毫秒）',
  status      VARCHAR(16)  NOT NULL DEFAULT 'SUCCESS' COMMENT '结果：SUCCESS-成功，FAILED-失败',
  error_msg   VARCHAR(512) NULL COMMENT '失败原因（截断）',
  created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '操作时间',
  PRIMARY KEY (id),
  KEY idx_oplogs_user_id (user_id),
  KEY idx_oplogs_module (module),
  KEY idx_oplogs_action (action),
  KEY idx_oplogs_status (status),
  KEY idx_oplogs_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='操作审计日志表（只追加，不记密码 / Key）';

CREATE TABLE ai_call_logs (
  id              BIGINT      NOT NULL AUTO_INCREMENT COMMENT '日志ID，主键自增',
  user_id         BIGINT      NULL COMMENT '调用者ID（未认证为空）',
  course_id       BIGINT      NULL COMMENT '关联课程ID（空表示通识问答）',
  session_uid     VARCHAR(64) NULL COMMENT '关联会话业务ID',
  scene           VARCHAR(32) NOT NULL COMMENT '业务场景：QA_ASK / QA_CONTINUE / LEARNING_PATH / GRAPH_EXTRACT 等',
  provider        VARCHAR(32) NULL COMMENT '模型提供方：ollama / deepseek 等',
  model           VARCHAR(100) NULL COMMENT '模型标识',
  prompt_tokens   INT         NOT NULL DEFAULT 0 COMMENT '输入 token 估算',
  completion_tokens INT       NOT NULL DEFAULT 0 COMMENT '输出 token 估算',
  duration_ms     INT         NULL COMMENT '调用耗时（毫秒）',
  success         TINYINT  NOT NULL DEFAULT 1 COMMENT '1-成功，0-失败或降级兜底',
  error_msg       VARCHAR(255) NULL COMMENT '失败原因（截断）',
  created_at      DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '调用时间',
  PRIMARY KEY (id),
  KEY idx_ai_course_created (course_id, created_at),
  KEY idx_ai_user_created (user_id, created_at),
  KEY idx_ai_created_at (created_at),
  KEY idx_ai_scene (scene)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='AI 调用用量日志表';

CREATE TABLE system_configs (
  id           BIGINT       NOT NULL AUTO_INCREMENT COMMENT '配置ID，主键自增',
  config_key   VARCHAR(128) NOT NULL COMMENT '配置键，唯一',
  config_value TEXT         NULL COMMENT '配置值（敏感项加密存储，接口不回显）',
  config_group VARCHAR(64)  NULL COMMENT '配置分组',
  config_type  VARCHAR(20)  NOT NULL DEFAULT 'STRING' COMMENT '类型：STRING / NUMBER / BOOLEAN / JSON',
  description  VARCHAR(512) NULL COMMENT '配置说明',
  is_public    TINYINT   NOT NULL DEFAULT 0 COMMENT '是否公开：0-不公开，1-公开',
  created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  updated_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (id),
  UNIQUE KEY uk_system_configs_key (config_key),
  KEY idx_configs_group (config_group)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='系统配置表';
