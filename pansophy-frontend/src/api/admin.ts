import request from './request'
import type {
  AiUsagePage,
  ApiResponse,
  ConfigView,
  HealthView,
  LoginLogView,
  OperationLogView,
  PageResult,
} from './types'

export interface LogQuery {
  page?: number
  size?: number
  userId?: number
  username?: string
  action?: string
  status?: string
  scene?: string
  courseId?: number
  from?: string
  to?: string
}

export function fetchOperationLogs(params: LogQuery) {
  return request.get<unknown, ApiResponse<PageResult<OperationLogView>>>(
    '/admin/audit/operation-logs',
    { params },
  )
}

export function fetchLoginLogs(params: LogQuery) {
  return request.get<unknown, ApiResponse<PageResult<LoginLogView>>>(
    '/admin/audit/login-logs',
    { params },
  )
}

export function fetchAiUsage(params: LogQuery) {
  return request.get<unknown, ApiResponse<AiUsagePage>>('/admin/audit/ai-usage', { params })
}

export function fetchConfigs() {
  return request.get<unknown, ApiResponse<ConfigView[]>>('/admin/audit/configs')
}

export function fetchHealth() {
  return request.get<unknown, ApiResponse<HealthView>>('/admin/audit/health')
}
