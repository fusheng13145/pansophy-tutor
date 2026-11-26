<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { fetchMeApi, logoutApi } from '@/api/auth'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()
const error = ref('')

const roleLabel = computed(() => {
  const map: Record<string, string> = { ADMIN: '管理员', TEACHER: '教师', STUDENT: '学生' }
  return map[userStore.role] ?? userStore.role
})

const workspaceCards = computed(() => {
  switch (userStore.role) {
    case 'ADMIN':
      return ['用户与角色管理', '系统配置', '操作与登录审计']
    case 'TEACHER':
      return ['课程与知识库维护', '知识点与图谱管理', '教学内容校验']
    default:
      return ['智能问答与溯源', '知识图谱浏览', '个性化学习路径']
  }
})

onMounted(async () => {
  try {
    const resp = await fetchMeApi()
    userStore.setUser(resp.data)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '登录状态已失效'
  }
})

async function onLogout() {
  try {
    await logoutApi()
  } catch {
    // 登出接口异常不阻断本地退出
  }
  userStore.clear()
  await router.push({ name: 'login' })
}
</script>

<template>
  <div class="page">
    <header class="topbar">
      <span class="brand">泛知助教</span>
      <div class="topbar-user">
        <span class="user-meta">{{ userStore.user?.nickname || userStore.user?.username }}</span>
        <span class="role-tag">{{ roleLabel }}</span>
        <button class="btn btn-ghost" type="button" @click="onLogout">退出登录</button>
      </div>
    </header>

    <main class="page-body">
      <p v-if="error" class="form-error">{{ error }}</p>

      <section class="panel">
        <h2 class="panel-title">当前账号</h2>
        <dl class="meta-list">
          <dt>账号</dt>
          <dd>{{ userStore.user?.username }}</dd>
          <dt>昵称</dt>
          <dd>{{ userStore.user?.nickname ?? '—' }}</dd>
          <dt>角色</dt>
          <dd>{{ roleLabel }}</dd>
          <dt>状态</dt>
          <dd>{{ userStore.user?.status === 'ACTIVE' ? '启用' : '已禁用' }}</dd>
        </dl>
      </section>

      <section class="panel">
        <h2 class="panel-title">工作台</h2>
        <div class="card-grid">
          <div v-for="item in workspaceCards" :key="item" class="placeholder-card">
            {{ item }}
            <span class="placeholder-hint">待对应模块接入</span>
          </div>
        </div>
        <div v-if="userStore.role === 'ADMIN'" class="home-actions">
          <router-link class="btn btn-ghost" to="/admin/audit">进入管理审计</router-link>
        </div>
        <div class="home-actions">
          <router-link class="btn btn-ghost" to="/documents">知识库文档</router-link>
        </div>
      </section>
    </main>
  </div>
</template>
