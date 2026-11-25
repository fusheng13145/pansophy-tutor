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
├── docs/                # 需求、排期、验收、论文研读（权威依据）
├── pansophy-backend/    # 应用服务层：接口、RBAC、业务编排、引擎适配
├── pansophy-engine/     # 检索增强层：Python FastAPI（KG + RAG）
├── pansophy-frontend/   # 前端 SPA
└── deploy/              # 中间件编排样例
```

## 端口规划

| 服务 | 端口 | 暴露范围 |
| --- | --- | --- |
| 后端 API | 8080 | 本机 / 网关反代 |
| 前端 dev server | 5180 | 仅开发态，生产静态托管 |
| AI 引擎 | 8001 | 仅本机 / 内网 |
| MySQL | 3306 | 仅本机 / 内网 |
| Redis | 6379 | 仅本机 / 内网 |
| Neo4j Bolt / Browser | 7687 / 7474 | 内网 / 调试可选 |
| MinIO API / Console | 9000 / 9001 | 仅本机 / 内网 |

## 本地启动

1. 复制环境变量模板并填写：`cp .env.example .env`
2. 启动中间件：`docker compose -f deploy/docker-compose.yml up -d`
3. 后端：见 `pansophy-backend/`，`mvn spring-boot:run`
4. 引擎：见 `pansophy-engine/`，`uvicorn app.main:app --reload --port 8001`
5. 前端：见 `pansophy-frontend/`，`npm run dev`

## 初始演示账号

首次启动由 Flyway 迁移 `V2__seed_users.sql` 写入三个种子账号，仅用于本地演示，部署前应修改密码或删除：

| 角色 | 账号 | 初始密码 |
| --- | --- | --- |
| 管理员 ADMIN | `admin` | `Admin@12345` |
| 教师 TEACHER | `teacher` | `Teacher@123` |
| 学生 STUDENT | `student` | `Student@123` |

学生可通过注册页自助注册（默认学生角色）；教师、管理员由后台分配。

## 环境要求

- JDK 21、Maven 3.9+
- Node 20+、npm 10+
- Python 3.11
- Docker（中间件可选，亦可本机直装）
