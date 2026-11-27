/** 按角色过滤的侧边导航定义；前端隐藏入口仅为体验优化，权限以后端校验为准。 */

export type Role = 'ADMIN' | 'TEACHER' | 'STUDENT'

export interface NavItem {
  label: string
  path: string
  roles: Role[]
}

export interface NavGroup {
  label: string
  items: NavItem[]
}

export const NAV_GROUPS: NavGroup[] = [
  {
    label: '概览',
    items: [{ label: '工作台', path: '/', roles: ['ADMIN', 'TEACHER', 'STUDENT'] }],
  },
  {
    label: '学习',
    items: [
      { label: '智能问答', path: '/chat', roles: ['ADMIN', 'TEACHER', 'STUDENT'] },
      { label: '图谱浏览', path: '/graph', roles: ['ADMIN', 'TEACHER', 'STUDENT'] },
      { label: '学习路径', path: '/path', roles: ['STUDENT', 'TEACHER'] },
    ],
  },
  {
    label: '教学管理',
    items: [
      { label: '知识库文档', path: '/documents', roles: ['TEACHER', 'ADMIN'] },
      { label: '知识点与图谱', path: '/knowledge', roles: ['TEACHER', 'ADMIN'] },
      { label: '内容校验', path: '/review', roles: ['TEACHER', 'ADMIN'] },
    ],
  },
  {
    label: '平台管理',
    items: [
      { label: '用户与角色', path: '/admin/users', roles: ['ADMIN'] },
      { label: '在线会话', path: '/admin/sessions', roles: ['ADMIN'] },
      { label: '管理审计', path: '/admin/audit', roles: ['ADMIN'] },
    ],
  },
]

export function navGroupsFor(role: string): NavGroup[] {
  return NAV_GROUPS.map((group) => ({
    ...group,
    items: group.items.filter((item) => item.roles.includes(role as Role)),
  })).filter((group) => group.items.length > 0)
}

export const ROLE_LABEL: Record<string, string> = {
  ADMIN: '管理员',
  TEACHER: '教师',
  STUDENT: '学生',
}
