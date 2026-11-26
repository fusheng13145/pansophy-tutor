<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { fetchSessions, revokeSession } from '@/api/users'
import type { SessionView } from '@/api/types'

const records = ref<SessionView[]>([])
const error = ref('')

async function load() {
  error.value = ''
  try {
    records.value = (await fetchSessions()).data
  } catch (e) {
    error.value = e instanceof Error ? e.message : '加载会话失败'
  }
}

async function onRevoke(session: SessionView) {
  if (!window.confirm(`确定强制下线账号「${session.username ?? session.userId}」的该会话吗？`)) {
    return
  }
  error.value = ''
  try {
    await revokeSession(session.id)
    await load()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '强制下线失败'
  }
}

onMounted(load)
</script>

<template>
  <section class="panel">
    <h2 class="panel-title">在线会话（{{ records.length }}）</h2>
    <p v-if="error" class="form-error">{{ error }}</p>
    <table class="data-table">
      <thead>
        <tr>
          <th>账号</th>
          <th>设备</th>
          <th>来源 IP</th>
          <th>状态</th>
          <th>最后活动</th>
          <th>过期时间</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="session in records" :key="session.id">
          <td>{{ session.username ?? '—' }}</td>
          <td>{{ session.device ?? '—' }}</td>
          <td>{{ session.ipAddress ?? '—' }}</td>
          <td>
            <span class="badge" :class="session.status === 'ACTIVE' ? 'badge-up' : 'badge-unknown'">
              {{ session.status === 'ACTIVE' ? '有效' : '已失效' }}
            </span>
          </td>
          <td>{{ session.lastActivityAt ?? '—' }}</td>
          <td>{{ session.expiresAt ?? '—' }}</td>
          <td>
            <button
              v-if="session.status === 'ACTIVE'"
              class="btn btn-ghost"
              type="button"
              @click="onRevoke(session)"
            >
              强制下线
            </button>
            <span v-else class="placeholder-hint">—</span>
          </td>
        </tr>
        <tr v-if="!records.length">
          <td colspan="7" class="empty">暂无会话记录</td>
        </tr>
      </tbody>
    </table>
  </section>
</template>
