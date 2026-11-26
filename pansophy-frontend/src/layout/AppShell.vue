<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { logoutApi } from '@/api/auth'
import { useUserStore } from '@/stores/user'
import { useThemeStore } from '@/stores/theme'
import { navGroupsFor, ROLE_LABEL } from './nav'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const themeStore = useThemeStore()

const themeLabel = computed(
  () => ({ light: '明色', dark: '暗色', system: '跟随系统' })[themeStore.preference],
)

const groups = computed(() => navGroupsFor(userStore.role))

const roleLabel = computed(() => ROLE_LABEL[userStore.role] ?? userStore.role)

const pageTitle = computed(() => (route.meta.title as string) ?? '工作台')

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
  <div class="shell">
    <aside class="sidebar">
      <div class="sidebar-brand">泛知助教</div>
      <nav v-for="group in groups" :key="group.label" class="nav-group">
        <div class="nav-group-label">{{ group.label }}</div>
        <router-link
          v-for="item in group.items"
          :key="item.path"
          class="nav-link"
          :class="{ active: route.path === item.path }"
          :to="item.path"
        >
          {{ item.label }}
        </router-link>
      </nav>
    </aside>

    <div class="shell-main">
      <header class="topbar">
        <span class="topbar-title">{{ pageTitle }}</span>
        <div class="topbar-user">
          <span class="user-meta">{{ userStore.user?.nickname || userStore.user?.username }}</span>
          <span class="role-tag">{{ roleLabel }}</span>
          <button class="btn btn-ghost theme-toggle" type="button" @click="themeStore.cycle()">
            <svg v-if="themeStore.preference === 'light'" viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" aria-hidden="true">
              <circle cx="8" cy="8" r="3" />
              <path d="M8 1.5v1.5M8 13v1.5M1.5 8H3M13 8h1.5M3.4 3.4l1 1M11.6 11.6l1 1M12.6 3.4l-1 1M4.4 11.6l-1 1" />
            </svg>
            <svg v-else-if="themeStore.preference === 'dark'" viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" aria-hidden="true">
              <path d="M13.5 9.5A5.5 5.5 0 0 1 6.5 2.5a5.5 5.5 0 1 0 7 7Z" />
            </svg>
            <svg v-else viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" aria-hidden="true">
              <rect x="2" y="3" width="12" height="8" rx="1.5" />
              <path d="M6 13.5h4M8 11v2.5" />
            </svg>
            {{ themeLabel }}
          </button>
          <button class="btn btn-ghost" type="button" @click="onLogout">退出登录</button>
        </div>
      </header>
      <main class="page-body">
        <router-view />
      </main>
    </div>
  </div>
</template>
