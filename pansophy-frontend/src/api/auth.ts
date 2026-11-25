import request from './request'
import type { ApiResponse, LoginResponse, UserView } from './types'

export interface LoginPayload {
  username: string
  password: string
}

export interface RegisterPayload {
  username: string
  password: string
  nickname?: string
}

export function loginApi(payload: LoginPayload) {
  return request.post<unknown, ApiResponse<LoginResponse>>('/auth/login', payload)
}

export function registerApi(payload: RegisterPayload) {
  return request.post<unknown, ApiResponse<LoginResponse>>('/auth/register', payload)
}

export function fetchMeApi() {
  return request.get<unknown, ApiResponse<UserView>>('/auth/me')
}

export function logoutApi() {
  return request.post<unknown, ApiResponse<null>>('/auth/logout')
}
