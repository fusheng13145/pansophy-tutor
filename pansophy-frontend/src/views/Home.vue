<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { fetchMeApi } from '@/api/auth'
import { useUserStore } from '@/stores/user'
import { navGroupsFor, ROLE_LABEL } from '@/layout/nav'

const userStore = useUserStore()
const error = ref('')

const roleLabel = computed(() => ROLE_LABEL[userStore.role] ?? userStore.role)

const entryGroups = computed(() =>
  navGroupsFor(userStore.role)
    .map((group) => ({ ...group, items: group.items.filter((item) => item.path !== '/') }))
    .filter((group) => group.items.length > 0),
)

onMounted(async () => {
  try {
    const resp = await fetchMeApi()
    userStore.setUser(resp.data)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '登录状态已失效'
  }
})
</script>

<template>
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

  <section v-for="group in entryGroups" :key="group.label" class="panel">
    <h2 class="panel-title">{{ group.label }}</h2>
    <div class="card-grid">
      <router-link v-for="item in group.items" :key="item.path" class="placeholder-card" :to="item.path">
        {{ item.label }}
      </router-link>
    </div>
  </section>
</template>
