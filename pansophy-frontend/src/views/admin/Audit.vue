<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  fetchAiUsage,
  fetchConfigs,
  fetchHealth,
  fetchLoginLogs,
  fetchOperationLogs,
} from '@/api/admin'
import type {
  AiUsagePage,
  ConfigView,
  HealthView,
  LoginLogView,
  OperationLogView,
  PageResult,
} from '@/api/types'

const router = useRouter()
const error = ref('')

const tabs = [
  { key: 'health', label: '健康状态' },
  { key: 'operation', label: '操作日志' },
  { key: 'login', label: '登录日志' },
  { key: 'ai', label: 'AI 用量' },
  { key: 'config', label: '系统配置' },
] as const

type TabKey = (typeof tabs)[number]['key']
const activeTab = ref<TabKey>('health')
const loaded = new Set<TabKey>()

const health = ref<HealthView | null>(null)
const opLogs = ref<PageResult<OperationLogView> | null>(null)
const loginLogs = ref<PageResult<LoginLogView> | null>(null)
const aiUsage = ref<AiUsagePage | null>(null)
const configs = ref<ConfigView[]>([])

async function loadHealth() {
  health.value = (await fetchHealth()).data
}

async function loadOperation() {
  opLogs.value = (await fetchOperationLogs({ page: 1, size: 20 })).data
}

async function loadLogin() {
  loginLogs.value = (await fetchLoginLogs({ page: 1, size: 20 })).data
}

async function loadAi() {
  aiUsage.value = (await fetchAiUsage({ page: 1, size: 20 })).data
}

async function loadConfigs() {
  configs.value = (await fetchConfigs()).data
}

async function load(tab: TabKey) {
  error.value = ''
  try {
    if (tab === 'health') await loadHealth()
    else if (tab === 'operation') await loadOperation()
    else if (tab === 'login') await loadLogin()
    else if (tab === 'ai') await loadAi()
    else if (tab === 'config') await loadConfigs()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '加载失败'
  }
}

function switchTab(tab: TabKey) {
  activeTab.value = tab
  if (!loaded.has(tab)) {
    loaded.add(tab)
    void load(tab)
  }
}

function statusClass(status: string | null | undefined): string {
  if (status === 'UP') return 'badge badge-up'
  if (status === 'DOWN') return 'badge badge-down'
  return 'badge badge-unknown'
}

onMounted(() => {
  loaded.add('health')
  void loadHealth().catch((e) => {
    error.value = e instanceof Error ? e.message : '加载失败'
  })
})

function goHome() {
  router.push({ name: 'home' })
}
</script>

<template>
  <div class="page">
    <header class="topbar">
      <span class="brand">泛知助教 · 管理审计</span>
      <div class="topbar-user">
        <button class="btn btn-ghost" type="button" @click="goHome">返回首页</button>
      </div>
    </header>

    <main class="page-body">
      <p v-if="error" class="form-error">{{ error }}</p>

      <nav class="tab-bar">
        <button
          v-for="tab in tabs"
          :key="tab.key"
          type="button"
          class="tab-btn"
          :class="{ active: activeTab === tab.key }"
          @click="switchTab(tab.key)"
        >
          {{ tab.label }}
        </button>
      </nav>

      <!-- 健康状态 -->
      <section v-if="activeTab === 'health'" class="panel">
        <h2 class="panel-title">依赖健康状态</h2>
        <div class="card-grid">
          <div v-for="dep in health?.dependencies ?? []" :key="dep.name" class="placeholder-card">
            <div class="dep-row">
              <span class="dep-name">{{ dep.name }}</span>
              <span :class="statusClass(dep.status)">{{ dep.status }}</span>
            </div>
            <span class="placeholder-hint">{{ dep.detail ?? '—' }}</span>
          </div>
        </div>
      </section>

      <!-- 操作日志 -->
      <section v-if="activeTab === 'operation'" class="panel">
        <h2 class="panel-title">操作日志</h2>
        <table class="data-table">
          <thead>
            <tr>
              <th>时间</th>
              <th>操作人</th>
              <th>模块</th>
              <th>动作</th>
              <th>目标</th>
              <th>状态</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="log in opLogs?.records ?? []" :key="log.id">
              <td>{{ log.createdAt ?? '—' }}</td>
              <td>{{ log.username ?? '—' }}</td>
              <td>{{ log.module ?? '—' }}</td>
              <td>{{ log.action ?? '—' }}</td>
              <td>{{ log.target ?? '—' }}</td>
              <td>{{ log.status ?? '—' }}</td>
            </tr>
            <tr v-if="!(opLogs?.records?.length)">
              <td colspan="6" class="empty">暂无操作日志</td>
            </tr>
          </tbody>
        </table>
      </section>

      <!-- 登录日志 -->
      <section v-if="activeTab === 'login'" class="panel">
        <h2 class="panel-title">登录日志</h2>
        <table class="data-table">
          <thead>
            <tr>
              <th>时间</th>
              <th>账号</th>
              <th>结果</th>
              <th>来源 IP</th>
              <th>原因</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="log in loginLogs?.records ?? []" :key="log.id">
              <td>{{ log.createdAt ?? '—' }}</td>
              <td>{{ log.username ?? '—' }}</td>
              <td>{{ log.loginStatus ?? '—' }}</td>
              <td>{{ log.ipAddress ?? '—' }}</td>
              <td>{{ log.failureReason ?? '—' }}</td>
            </tr>
            <tr v-if="!(loginLogs?.records?.length)">
              <td colspan="5" class="empty">暂无登录日志</td>
            </tr>
          </tbody>
        </table>
      </section>

      <!-- AI 用量 -->
      <section v-if="activeTab === 'ai'" class="panel">
        <h2 class="panel-title">AI 用量汇总</h2>
        <div class="card-grid">
          <div class="placeholder-card">
            <span class="placeholder-hint">总调用</span>
            <strong>{{ aiUsage?.summary.totalCalls ?? 0 }}</strong>
          </div>
          <div class="placeholder-card">
            <span class="placeholder-hint">成功 / 失败</span>
            <strong>{{ aiUsage?.summary.successCalls ?? 0 }} / {{ aiUsage?.summary.failedCalls ?? 0 }}</strong>
          </div>
          <div class="placeholder-card">
            <span class="placeholder-hint">输入 token</span>
            <strong>{{ aiUsage?.summary.totalPromptTokens ?? 0 }}</strong>
          </div>
          <div class="placeholder-card">
            <span class="placeholder-hint">输出 token</span>
            <strong>{{ aiUsage?.summary.totalCompletionTokens ?? 0 }}</strong>
          </div>
        </div>

        <table class="data-table usage-table">
          <thead>
            <tr>
              <th>时间</th>
              <th>场景</th>
              <th>提供方</th>
              <th>模型</th>
              <th>输入 / 输出 token</th>
              <th>结果</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="log in aiUsage?.page.records ?? []" :key="log.id">
              <td>{{ log.createdAt ?? '—' }}</td>
              <td>{{ log.scene ?? '—' }}</td>
              <td>{{ log.provider ?? '—' }}</td>
              <td>{{ log.model ?? '—' }}</td>
              <td>{{ log.promptTokens ?? 0 }} / {{ log.completionTokens ?? 0 }}</td>
              <td>{{ log.success === 1 ? '成功' : '失败' }}</td>
            </tr>
            <tr v-if="!(aiUsage?.page.records?.length)">
              <td colspan="6" class="empty">暂无 AI 调用记录</td>
            </tr>
          </tbody>
        </table>
      </section>

      <!-- 系统配置 -->
      <section v-if="activeTab === 'config'" class="panel">
        <h2 class="panel-title">系统配置</h2>
        <table class="data-table">
          <thead>
            <tr>
              <th>配置键</th>
              <th>分组</th>
              <th>类型</th>
              <th>说明</th>
              <th>值</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in configs" :key="item.configKey">
              <td>{{ item.configKey }}</td>
              <td>{{ item.configGroup ?? '—' }}</td>
              <td>{{ item.configType ?? '—' }}</td>
              <td>{{ item.description ?? '—' }}</td>
              <td>{{ item.value ?? '••••' }}</td>
            </tr>
            <tr v-if="!configs.length">
              <td colspan="5" class="empty">暂无系统配置</td>
            </tr>
          </tbody>
        </table>
      </section>
    </main>
  </div>
</template>

<style scoped>
.tab-bar {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.tab-btn {
  border: 1px solid var(--color-border);
  background: var(--color-panel);
  border-radius: var(--radius);
  padding: 8px 16px;
  font-size: 13px;
  font-family: var(--font-sans);
  color: rgba(255, 255, 255, 0.7);
  cursor: pointer;
  transition: var(--transition);
}

.tab-btn:hover {
  color: #ffffff;
  background: var(--color-panel-hover);
}

.tab-btn.active {
  background: var(--color-indigo);
  border-color: var(--color-indigo);
  color: #ffffff;
}

.usage-table {
  margin-top: var(--spacing-20);
}

.dep-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.dep-name {
  font-size: 15px;
  font-weight: 500;
}

.badge {
  border-radius: 999px;
  padding: 2px 10px;
  font-size: 12px;
}

.badge-up {
  color: var(--color-green);
  background: rgba(39, 174, 96, 0.12);
}

.badge-down {
  color: var(--color-red);
  background: rgba(235, 87, 87, 0.12);
}

.badge-unknown {
  color: var(--text-muted);
  background: var(--color-panel-hover);
}
</style>
