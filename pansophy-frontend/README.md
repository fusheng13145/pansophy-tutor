# pansophy-frontend · 泛知助教前端

基于 Vue 3 + TypeScript + Vite 的单页应用，对应需求文档中的前端交互层：智能问答、知识可视化、学习路径、知识库与管理后台界面。

## 技术栈

- Vue 3（`<script setup>` SFC）
- TypeScript
- Vite 8
- Pinia（状态管理）
- Vue Router 4
- axios（统一请求层）
- ECharts（图谱 / 图表可视化）

## 目录结构

```
src/
├── api/          # 请求层：request.ts 实例与拦截器，按业务域拆分模块
├── router/       # 路由表与登录 / 角色守卫
├── stores/       # Pinia 状态（user 等）
├── views/        # 页面：student / teacher / admin
├── components/   # 通用组件
├── types/        # 前端类型定义
├── utils/        # 工具函数
├── config/       # 前端静态配置
└── assets/       # 静态资源
```

## 常用脚本

```bash
npm install        # 安装依赖
npm run dev        # 开发服务器，http://localhost:5173
npm run build      # 类型检查 + 生产构建
npm run test       # vitest 单元测试（纯函数 / 派生逻辑）
npm run preview    # 预览生产产物
```

## 接口代理

开发态 Vite 将 `/api` 代理到后端 `http://127.0.0.1:8080`，后端控制器路径自带 `/api/v1` 前缀，代理不做前缀剥离。后端端口被占用时，可用环境变量改代理目标并同时改 dev 端口：

```bash
VITE_PROXY_TARGET=http://127.0.0.1:8081 npm run dev -- --port 5174
```

## 对接说明

- 请求拦截器自动携带 `Authorization: Bearer <token>`（token 存于 user store）；
- 响应拦截器统一解包响应信封，401 清理登录态并跳转登录页，业务错误信息透传展示；
- 默认请求超时 15s；问答（150s）与文档上传 / 合并（360s，同步等待入库）单独放宽，覆盖云端与本机 Ollama 降级；
- 当前所有外部文本均按纯文本插值渲染（无 `v-html`），未引入富文本；后续若引入富文本，须同时引入 DOMPurify 等消毒方案。
