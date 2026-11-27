import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { useUserStore } from '@/stores/user'

const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/Login.vue'),
    meta: { public: true },
  },
  {
    path: '/register',
    name: 'register',
    component: () => import('@/views/Register.vue'),
    meta: { public: true },
  },
  {
    path: '/',
    component: () => import('@/layout/AppShell.vue'),
    children: [
      {
        path: '',
        name: 'home',
        component: () => import('@/views/Home.vue'),
        meta: { title: '工作台' },
      },
      {
        path: 'chat',
        name: 'chat',
        component: () => import('@/views/chat/Chat.vue'),
        meta: { title: '智能问答', roles: ['ADMIN', 'TEACHER', 'STUDENT'] },
      },
      {
        path: 'graph',
        name: 'graph',
        component: () => import('@/views/graph/Graph.vue'),
        meta: { title: '图谱浏览', roles: ['ADMIN', 'TEACHER', 'STUDENT'] },
      },
      {
        path: 'path',
        name: 'learning-path',
        component: () => import('@/views/path/LearningPath.vue'),
        meta: { title: '学习路径', roles: ['STUDENT', 'TEACHER'] },
      },
      {
        path: 'documents',
        name: 'documents',
        component: () => import('@/views/kb/Documents.vue'),
        meta: { title: '知识库文档', roles: ['TEACHER', 'ADMIN'] },
      },
      {
        path: 'knowledge',
        name: 'knowledge',
        component: () => import('@/views/knowledge/Knowledge.vue'),
        meta: { title: '知识点与图谱', roles: ['TEACHER', 'ADMIN'] },
      },
      {
        path: 'review',
        name: 'review',
        component: () => import('@/views/review/Review.vue'),
        meta: { title: '内容校验', roles: ['TEACHER', 'ADMIN'] },
      },
      {
        path: 'admin/users',
        name: 'admin-users',
        component: () => import('@/views/admin/Users.vue'),
        meta: { title: '用户与角色', roles: ['ADMIN'] },
      },
      {
        path: 'admin/sessions',
        name: 'admin-sessions',
        component: () => import('@/views/admin/Sessions.vue'),
        meta: { title: '在线会话', roles: ['ADMIN'] },
      },
      {
        path: 'admin/audit',
        name: 'admin-audit',
        component: () => import('@/views/admin/Audit.vue'),
        meta: { title: '管理审计', roles: ['ADMIN'] },
      },
    ],
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to) => {
  const user = useUserStore()
  if (!to.meta.public && !user.isAuthenticated) {
    return { name: 'login' }
  }
  if (to.meta.public && user.isAuthenticated) {
    return { name: 'home' }
  }
  const roles = to.meta.roles as string[] | undefined
  if (roles && !roles.includes(user.role)) {
    return { name: 'home' }
  }
  return true
})

export default router
