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

/** 系统配置视图（敏感项不回显值）。 */
export interface ConfigView {
  configKey: string
  configGroup: string | null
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
