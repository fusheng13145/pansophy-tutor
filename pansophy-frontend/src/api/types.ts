/** 与后端统一响应信封对齐。 */
export interface ApiResponse<T> {
  code: number
  message: string
  data: T
  timestamp: number
}

/** 当前登录用户视图（不含密码摘要）。 */
export interface UserView {
  id: number
  username: string
  nickname: string | null
  role: string
  status: string
  avatarUrl: string | null
  lastLoginAt: string | null
}

/** 登录 / 注册成功响应。 */
export interface LoginResponse {
  token: string
  expiresIn: number
  user: UserView
}

/** 通用分页结果。 */
export interface PageResult<T> {
  records: T[]
  total: number
  page: number
  size: number
}

/** 操作日志视图。 */
export interface OperationLogView {
  id: number
  userId: number | null
  username: string | null
  module: string | null
  action: string | null
  target: string | null
  targetId: string | null
  ip: string | null
  method: string | null
  durationMs: number | null
  status: string | null
  errorMsg: string | null
  createdAt: string | null
}

/** 登录日志视图。 */
export interface LoginLogView {
  id: number
  userId: number | null
  username: string | null
  loginStatus: string | null
  ipAddress: string | null
  failureReason: string | null
  createdAt: string | null
}

/** AI 调用明细视图。 */
export interface AiUsageView {
  id: number
  userId: number | null
  courseId: number | null
  sessionUid: string | null
  scene: string | null
  provider: string | null
  model: string | null
  promptTokens: number | null
  completionTokens: number | null
  durationMs: number | null
  success: number | null
  errorMsg: string | null
  createdAt: string | null
}

/** AI 用量汇总。 */
export interface AiUsageSummary {
  totalCalls: number
  successCalls: number
  failedCalls: number
  totalPromptTokens: number
  totalCompletionTokens: number
}

/** AI 用量分页 + 汇总。 */
export interface AiUsagePage {
  page: PageResult<AiUsageView>
  summary: AiUsageSummary
}

/** 审计 KPI：总量、成功 / 失败、成功率与今日 / 近 7 天。 */
export interface AuditKpi {
  total: number
  success: number
  failed: number
  successRate: number
  today: number
  last7Days: number
}

/** 审计概览：操作、登录、AI 三组 KPI。 */
export interface AuditSummary {
  operations: AuditKpi
  logins: AuditKpi
  aiCalls: AuditKpi
}

/** AI 用量聚合行。 */
export interface AiUsageBucket {
  key: string
  label: string
  calls: number
  successCalls: number
  failedCalls: number
  promptTokens: number
  completionTokens: number
}

/** AI 调用按日趋势。 */
export interface AiUsageDaily {
  date: string
  calls: number
  successCalls: number
  failedCalls: number
  promptTokens: number
  completionTokens: number
}

/** AI 用量聚合视图。 */
export interface AiUsageAggregate {
  byCourse: AiUsageBucket[]
  byScene: AiUsageBucket[]
  daily: AiUsageDaily[]
}

/** 文档分片上传会话。 */
export interface UploadSessionView {
  id: number
  courseId: number
  chapterId: number | null
  fileName: string
  fileSize: number
  fileType: string
  chunkSize: number
  totalChunks: number
  uploadedChunks: number
  uploadedIndexes: number[]
  percent: number
  status: string
  documentId: number | null
}

/** 系统配置视图（敏感项不回显值）。 */
export interface ConfigView {
  configKey: string
  configGroup: string | null
  sortOrder: number | null
  configType: string | null
  description: string | null
  isPublic: number | null
  value: string | null
}

/** 依赖健康状态。 */
export interface HealthDependency {
  name: string
  status: 'UP' | 'DOWN' | 'UNKNOWN' | string
  detail: string | null
}

/** 健康状态视图。 */
export interface HealthView {
  service: string
  status: string
  dependencies: HealthDependency[]
}

/** 课程视图。 */
export interface CourseView {
  id: number
  name: string
  code: string
  description: string | null
  ownerId: number | null
  status: string
  createdAt: string | null
}

/** 章节视图。 */
export interface ChapterView {
  id: number
  courseId: number
  parentId: number | null
  title: string
  orderIndex: number
}

/** 知识库文档视图。 */
export interface DocumentView {
  id: number
  courseId: number
  chapterId: number | null
  title: string
  fileName: string
  fileType: string | null
  fileSize: number | null
  version: number
  status: string
  chunkCount: number
  uploaderId: number | null
  createdAt: string | null
  updatedAt: string | null
}

/** 文档版本历史条目（不回显对象存储内部键）。 */
export interface DocumentVersionView {
  id: number
  documentId: number
  version: number
  fileName: string
  fileType: string | null
  fileSize: number | null
  uploaderId: number | null
  active: boolean
  createdAt: string | null
}

/** 在线会话视图（管理员查看与强制下线，不暴露令牌摘要）。 */
export interface SessionView {
  id: number
  userId: number | null
  username: string | null
  device: string | null
  ipAddress: string | null
  userAgent: string | null
  status: string
  expiresAt: string | null
  lastActivityAt: string | null
  createdAt: string | null
}

/** 管理员创建用户请求。 */
export interface CreateUserPayload {
  username: string
  password: string
  nickname?: string
  role: string
  avatarUrl?: string
}

/** 管理员编辑用户请求（部分更新，未传字段保持不变）。 */
export interface UpdateUserPayload {
  nickname?: string
  role?: string
  status?: string
}

/** 问答溯源条目：文档 / 章节 / 文本块 / 原文证据（QA-6）。 */
export interface SourceCitation {
  doc: string | null
  section: string | null
  chunk: string | null
  evidence: string | null
}

/** 问答请求（QA-1 / QA-5 / QA-7）。courseId 为空表示通识问答。 */
export interface QaAskRequest {
  question: string
  courseId?: number | null
  chapterId?: number | null
  sessionId?: string | null
  mode?: QaAnswerMode
  temperature?: number | null
}

/** 问答模式：hybrid 混合 / graph 仅图谱 / vector 仅向量 / llm 仅大模型。 */
export type QaAnswerMode = 'hybrid' | 'graph' | 'vector' | 'llm'

/** 问答链路状态：FULL 完整 / DEGRADED 降级 / UNAVAILABLE 不可用。 */
export type QaMode = 'FULL' | 'DEGRADED' | 'UNAVAILABLE' | string

/** 问答响应（QA-5 / QA-6 / QA-7）。 */
export interface QaAskResponse {
  sessionId: string
  answer: string
  answerMode: QaAnswerMode | null
  mode: QaMode
  provider: string | null
  model: string | null
  usedLlm: boolean
  graphDegraded: boolean
  /** 可选召回片段，结构以引擎契约为准，前端不做强类型约束。 */
  hits: unknown
  sources: SourceCitation[]
}

/** 问答历史消息视图（QA-7）。溯源仅 assistant 消息携带。 */
export interface QaMessageView {
  role: 'user' | 'assistant' | string
  content: string
  sources: SourceCitation[] | null
  createdAt: string | null
}

/** 问答会话列表项（QA-7）。courseId 为 null 表示通识会话。 */
export interface QaSessionView {
  sessionId: string
  title: string
  courseId: number | null
  messageCount: number
  lastMessage: string | null
  createdAt: string | null
  updatedAt: string | null
}

/** 问答会话详情（QA-7），供前端恢复历史对话。 */
export interface QaSessionDetail {
  sessionId: string
  title: string
  courseId: number | null
  updatedAt: string | null
  messages: QaMessageView[]
}

/** 图谱溯源条目（引擎契约 snake_case 原样透传）。 */
export interface KgProvenance {
  doc: string | null
  section: string | null
  chunk_index: number | null
  evidence: string | null
}

/** 图谱知识点节点（引擎 KnowledgeNode 透传，字段名保持引擎口径）。 */
export interface KgNodeView {
  type: string
  name: string
  definition: string | null
  aliases: string[]
  chapter: string | null
  order_index: number | null
  status: string
  course_ref: string | null
  chapter_ref: string | null
  provenance: KgProvenance | null
  /** 服务端子图返回的全局度数，用于标签分级。 */
  degree?: number
}

/** 图谱关系边（引擎 KnowledgeRelation 透传）。 */
export interface KgRelationView {
  source: string
  target: string
  type: string
  raw_label: string | null
  confidence: number | null
  provenance: KgProvenance | null
}

/** 图谱节点集响应信封 data。 */
export interface KgNodeGraph {
  nodes: KgNodeView[]
}

/** 图谱关系集响应信封 data。 */
export interface KgRelationGraph {
  relations: KgRelationView[]
}

/** 服务端图谱子图：overview / chapter / browse 三种模式的统一返回。 */
export interface KgSubgraph {
  mode: 'overview' | 'chapter' | 'browse'
  chapter: string | null
  chapterName: string
  anchor?: string | null
  page: number
  pageSize: number
  pageCount: number
  nodes: KgNodeView[]
  relations: KgRelationView[]
  /** 当前筛选范围（全课程或某章）的知识点总数。 */
  scopeNodes: number
  sampled: boolean
  hasMore: boolean
  totalNodes: number
  totalRelations: number
  relationTypeCounts: Record<string, number>
}

/** 目录树中的节：计数 + 每节代表知识点。 */
export interface KgCatalogSection {
  name: string
  knowledgeCount: number
  /** 目录只带代表知识点的名称与类型，不返回完整节点字段。 */
  samples: Array<Pick<KgNodeView, 'name' | 'type'>>
}

/** 目录树中的章。 */
export interface KgCatalogChapter {
  code: string
  name: string
  knowledgeCount: number
  sections: KgCatalogSection[]
}

/** 服务端目录树数据，前端不再为画树拉取全量节点。 */
export interface KgCatalog {
  chapters: KgCatalogChapter[]
  chapter: string | null
  chapterName: string
  totalNodes: number
  totalRelations: number
  relationTypeCounts: Record<string, number>
}

/** 知识点新增请求（CR-2）。 */
export interface KgNodeCreatePayload {
  name: string
  definition?: string | null
  type?: string | null
  aliases?: string[]
  chapter?: string | null
  chapterRef?: string | null
}

/** 知识点编辑请求（CR-3）。 */
export interface KgNodeUpdatePayload {
  newName?: string | null
  definition?: string | null
  aliases?: string[]
  chapter?: string | null
}

/** 同义 / 重复知识点合并请求（CR-3）。 */
export interface KgMergePayload {
  primary: string
  duplicates: string[]
}

/** 关系新增 / 编辑请求（CR-6）。 */
export interface KgRelationPayload {
  source: string
  target: string
  type?: string | null
  rawLabel?: string | null
  confidence?: number | null
}

/** 知识点状态流转请求：CANDIDATE / PENDING / APPROVED。 */
export interface KgStatusPayload {
  status: string
}

/** 路径节点学习状态：未学 / 进行中 / 已学（LP-4）。 */
export type PathLearnStatus = 'NOT_STARTED' | 'LEARNING' | 'LEARNED' | string

/** 路径节点视图（后端 PathNodeView）：图谱属性 + 个人学习状态。 */
export interface PathNodeView {
  nodeRef: string
  type: string | null
  definition: string | null
  chapter: string | null
  aliases: string[]
  orderIndex: number | null
  learnStatus: PathLearnStatus
}

/** 路径前驱依赖边：source(前置) -> target(后继)。 */
export interface PathEdgeView {
  source: string
  target: string
  type: string
}

/** 学习路径规划结果（LP-1 ~ LP-4）。 */
export interface PathPlanView {
  matched: boolean
  target: string | null
  message: string | null
  depth: number
  nodes: PathNodeView[]
  edges: PathEdgeView[]
}
