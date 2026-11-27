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
| 缓存 | Redis |
| 对象存储 | MinIO |
| 向量索引 | FAISS 类本地向量索引（独立向量库为演进项） |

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
2. 启动中间件：`docker compose -f deploy/docker-compose.yml up -d`（Docker 暂不使用时可本机直装 MySQL / Redis / MinIO）
3. 后端：见 `pansophy-backend/`，`mvn spring-boot:run`；文档对象存储由 `APP_STORAGE_PROVIDER` 选择（`local` 默认落 `data/uploads`，`minio` 落对象存储并需填 `MINIO_*` 凭据）
4. 引擎：见 `pansophy-engine/`，`uvicorn app.main:app --reload --port 8001`
5. 前端：见 `pansophy-frontend/`，`npm run dev`

## 初始演示账号

首次启动由 Flyway 迁移 `V2__seed_users.sql` 写入三个种子账号，仅用于本地演示，部署前应修改密码或删除：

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
