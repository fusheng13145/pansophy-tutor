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
