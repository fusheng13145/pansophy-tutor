import axios, { type AxiosInstance } from 'axios'
import { useUserStore } from '@/stores/user'

const request: AxiosInstance = axios.create({
  baseURL: '/api/v1',
  timeout: 15000,
})

request.interceptors.request.use((config) => {
  const user = useUserStore()
  if (user.token) {
    config.headers.Authorization = `Bearer ${user.token}`
  }
  return config
})

request.interceptors.response.use(
  (response) => response.data,
  (error) => {
    // TODO(AU): 401 跳登录、403 提示无权限、503 标注降级状态；骨架阶段先透传错误
    return Promise.reject(error)
  },
)

export default request
