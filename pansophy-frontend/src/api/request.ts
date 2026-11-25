import axios, { type AxiosInstance } from 'axios'
import router from '@/router'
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
    const status: number | undefined = error.response?.status
    const message: string = error.response?.data?.message ?? '请求失败，请稍后重试'
    if (status === 401) {
      const user = useUserStore()
      user.clear()
      if (router.currentRoute.value.name !== 'login') {
        router.push({ name: 'login' })
      }
    }
    return Promise.reject(new Error(message))
  },
)

export default request
