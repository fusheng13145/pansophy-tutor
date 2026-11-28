# 泛知助教（pansophy-tutor）

面向专业课程的知识图谱 + LLM 智能助教系统：课程知识库管理、RAG / GraphRAG 问答、知识可视化、学习路径推荐与账号权限管理。需求口径以 `docs/项目需求文档.md` 为准。

## 技术栈

| 层 | 选型 |
| --- | --- |
| 后端业务服务 | Spring Boot 3 · Java 21 · MyBatis-Plus · Maven |
| 前端交互层 | Vue 3 · TypeScript · Vite · Pinia · Vue Router · ECharts · axios |
| AI 引擎（检索增强层） | Python 3.11 · FastAPI（单进程，`rag/`、`kg/` 模块隔离） |
| 关系数据库 | MySQL（业务 / 课程元数据 / 用户权限 / 审计，不承载图谱主数据） |
| 图谱存储 | Neo4j（必选，由引擎经 Bolt 访问） |
| 缓存 / 会话 / 限流 | Redis（JWT 会话、登录失败节流、固定窗口限流，异常时进程内兜底） |
| 对象存储 | MinIO（`APP_STORAGE_PROVIDER=minio`）/ 本地目录（默认 `local`） |
| 向量 / 关键词索引 | 进程内索引（numpy 向量路 + BM25 关键词路 + RRF 融合）；独立向量库为演进项 |
| 大模型 / 嵌入 | 默认云端 OpenAI 兼容 API，云端不可用时降级本机 Ollama（`qwen2.5:7b-instruct` + `bge-m3`，同样走 OpenAI 兼容端点） |

## 目录结构

```
pansophy-tutor/
├── docs/                # 需求/排期/验收/论文研读（权威依据）+ 阶段一方案归档（范围基线、架构契约、语料与授权、评测规划、图谱 Schema）
├── pansophy-backend/    # 应用服务层：接口、RBAC、业务编排、引擎适配
├── pansophy-engine/     # 检索增强层：Python FastAPI（KG + RAG）
├── pansophy-frontend/   # 前端 SPA
└── deploy/              # 中间件编排样例
```

## 端口规划

| 服务 | 端口 | 暴露范围 |
| --- | --- | --- |
| 后端 API | 8080 | 本机 / 网关反代 |
| 前端 dev server | 5173 | 仅开发态，生产静态托管 |
| AI 引擎 | 8001 | 仅本机 / 内网 |
| MySQL | 3306 | 仅本机 / 内网 |
| Redis | 6379 | 仅本机 / 内网 |
| Neo4j Bolt / Browser | 7687 / 7474 | 内网 / 调试可选 |
| MinIO API / Console | 9000 / 9001 | 仅本机 / 内网 |

## 本地启动

环境变量按进程边界分两份（均不入库）：

- 根目录 `.env`：后端 Spring Boot 与 docker-compose 中间件变量，模板见根 `.env.example`；
- `pansophy-engine/.env`：Python 引擎自身变量（模型 / 嵌入 / Neo4j / 抽取检索），模板见 `pansophy-engine/.env.example`。

1. 分别复制两份模板并填写：根 `.env.example` → `.env`，`pansophy-engine/.env.example` → `pansophy-engine/.env`
   - 根 `.env` 至少填 `SPRING_DATASOURCE_PASSWORD` 与 ≥32 字节的 `APP_JWT_SECRET`；
   - 引擎 `.env` 填云端 `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL` 与 `EMBEDDING_API_KEY` / `EMBEDDING_BASE_URL` / `EMBEDDING_MODEL`；云端项缺失时自动走 Ollama 降级通道，两条通道均不可用时 `/health.model_config` 会列出缺失项，问答与入库按不可用返回（不伪装成功）。
2. 安装并启动 Ollama（默认 `127.0.0.1:11434`），拉取降级模型：
   ```powershell
   ollama pull qwen2.5:7b-instruct
   ollama pull bge-m3
   ```
3. 启动中间件：`docker compose -f deploy/docker-compose.yml up -d`（也可本机直装 MySQL / Redis / MinIO / Neo4j，端口见上表）
4. 后端：`cd pansophy-backend && mvn spring-boot:run`；文档对象存储由 `APP_STORAGE_PROVIDER` 选择（`local` 默认落 `data/uploads`，`minio` 需填 `MINIO_*` 凭据）
5. 引擎：`cd pansophy-engine && .venv\Scripts\python.exe -m uvicorn app.main:app --port 8001`（Linux/macOS 用 `.venv/bin/python`）；首次入库后自动写 `data/index_snapshot.json.gz`，重启会恢复索引，`/health.index` 可核对 `records / snapshot_loaded`；索引为空时课程问答返回 503，不会伪装成“资料无依据”。
6. 前端：`cd pansophy-frontend && npm run dev`（开发态 `/api` 由 Vite 代理到 `127.0.0.1:8080`）；若本机 8080 被占用，启动后端时指定 8081，并设 `VITE_PROXY_TARGET=http://127.0.0.1:8081`、用 `npm run dev -- --port 5180` 避开被占用的 5173。

## 模型与外部依赖

- 默认走云端 OpenAI 兼容 API（对话与嵌入各一套端点与密钥）；云端网络失败、401/402/429 或 5xx 时自动降级到本机 Ollama，仍使用 OpenAI 兼容协议，引擎不依赖 Ollama 私有 SDK。
- 本机降级固定两个模型：`qwen2.5:7b-instruct` 负责对话 / 抽取，`bge-m3` 负责 1024 维嵌入；两者能力不可互换，不能把对话模型当嵌入模型用。
- 云端与本地嵌入模型都必须是 1024 维；维度不一致会在启动 / 调用时显式报错，禁止混维索引。
- 上游 401/402/429 会翻译为可操作原因；云端与 Ollama 都不可用时问答返回 `503 + UNAVAILABLE`，入库文档置 `FAILED`，不返回伪装答案。
- 无真实云端 Key 时，将 `LLM_*` / `EMBEDDING_*` 的 Key 留空（或删除对应配置），保留 `MODEL_FALLBACK_ENABLED=true` 即可只走 Ollama；两条通道都不可用时 `/health.model_config` 会列出缺失项。

## 上传规格与安全

- 单次上传 ≤ 20MB，支持 PDF / DOCX / TXT；超过 20MB 自动走分片上传（单片 1~10MB，合并上限 200MB）。
- 入库前做扩展名白名单、PDF `%PDF` / DOCX `PK\x03\x04` 魔数比对、TXT 拒二进制、文件名净化与 SHA-256 摘要；分片合并前逐片复核摘要，失败会话置 `FAILED` 并留审计。
- 超限统一返回 `413`；登录 / 注册按 IP 限流（登录 10 次/60s），登录失败按「IP + 账户」5 次/15 分钟节流，均返回 `429`。

## 测试与验证

```bash
# 后端（先设置 JAVA_HOME=jdk-21）
cd pansophy-backend && mvn -o -q test

# 引擎
cd pansophy-engine && .venv/Scripts/python -m pytest -q

# 前端（类型检查 + 构建 & 单测是两道独立门禁）
cd pansophy-frontend && npm run build && npm run test
```

健康检查：引擎 `GET /health`（含模型配置校验），后端 `GET /actuator/health`，管理端 `GET /api/v1/admin/audit/health`（MySQL / Redis / 引擎依赖状态）。

## 初始演示账号

首次启动由 Flyway 迁移写入三个种子账号（`V2__seed_users.sql`，`V3` 统一口令），仅用于本地演示，部署前应修改密码或删除：

| 角色 | 账号 | 初始密码 |
| --- | --- | --- |
| 管理员 ADMIN | `admin` | `123456` |
| 教师 TEACHER | `teacher` | `123456` |
| 学生 STUDENT | `student` | `123456` |

学生可通过注册页自助注册（默认学生角色）；教师、管理员由后台分配。

## 环境要求

- JDK 21、Maven 3.9+
- Node 20+、npm 10+
- Python 3.11
- Docker（中间件可选，亦可本机直装）
