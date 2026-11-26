import request from './request'
import type {
  ApiResponse,
  CreateUserPayload,
  SessionView,
  UpdateUserPayload,
  UserView,
} from './types'

export function fetchUsers() {
  return request.get<unknown, ApiResponse<UserView[]>>('/admin/users')
}

export function createUser(payload: CreateUserPayload) {
  return request.post<unknown, ApiResponse<UserView>>('/admin/users', payload)
}

export function updateUser(id: number, payload: UpdateUserPayload) {
  return request.put<unknown, ApiResponse<UserView>>(`/admin/users/${id}`, payload)
}

export function resetUserPassword(id: number, newPassword: string) {
  return request.post<unknown, ApiResponse<null>>(`/admin/users/${id}/password`, {
    newPassword,
  })
}

export function fetchSessions() {
  return request.get<unknown, ApiResponse<SessionView[]>>('/admin/sessions')
}

export function revokeSession(id: number) {
  return request.post<unknown, ApiResponse<null>>(`/admin/sessions/${id}/revoke`)
}
