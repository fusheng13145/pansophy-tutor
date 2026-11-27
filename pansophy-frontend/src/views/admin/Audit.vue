<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import {
  fetchAiUsage,
  fetchAiUsageAggregate,
  fetchAuditSummary,
  fetchConfigs,
  fetchHealth,
  fetchLoginLogs,
  fetchOperationLogs,
} from '@/api/admin'
import type {
  AiUsageAggregate,
  AiUsagePage,
  AuditSummary,
  ConfigView,
  HealthView,
  LoginLogView,
  OperationLogView,
  PageResult,
} from '@/api/types'
import { ACTION_TEXT, AI_SCENE_TEXT, labelOf, toneOf } from '@/admin/labels'
import { groupConfigs } from '@/admin/configGroups'
import { formatDurationMs } from '@/utils/format'
import UsageTrendChart from '@/components/UsageTrendChart.vue'
import AuditKpiCards from '@/components/AuditKpiCards.vue'

const PAGE_SIZE = 20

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
const aiAggregate = ref<AiUsageAggregate | null>(null)
const summary = ref<AuditSummary | null>(null)
const configs = ref<ConfigView[]>([])
const configGroups = computed(() => groupConfigs(configs.value))
const error = ref('')

const opQuery = reactive({ userId: '', action: '', status: '', from: '', to: '' })
const loginQuery = reactive({ username: '', status: '', from: '', to: '' })
const aiQuery = reactive({ courseId: '', scene: '', from: '', to: '' })
const opPage = ref(1)
const loginPage = ref(1)
const aiPage = ref(1)

const ACTION_OPTIONS = ['CREATE', 'UPDATE', 'DELETE', 'STATE_CHANGE', 'IMPORT', 'EXPORT', 'EXECUTE']
const AI_SCENE_OPTIONS = ['QA_ASK', 'QA_CONTINUE']

/** 数字筛选框：空串不传参，非法值回退为 undefined。 */
function parseId(raw: string): number | undefined {
  const trimmed = raw.trim()
  if (!trimmed) return undefined
  const value = Number(trimmed)
  return Number.isFinite(value) ? value : undefined
}

function totalPages(total: number): number {
  return Math.max(1, Math.ceil(total / PAGE_SIZE))
}

async function loadHealth() {
  health.value = (await fetchHealth()).data
}

async function loadOperation() {
  opLogs.value = (await fetchOperationLogs({
    page: opPage.value,
    size: PAGE_SIZE,
    userId: parseId(opQuery.userId),
    action: opQuery.action || undefined,
    status: opQuery.status || undefined,
    from: opQuery.from || undefined,
    to: opQuery.to || undefined,
  })).data
}

async function loadLogin() {
  loginLogs.value = (await fetchLoginLogs({
    page: loginPage.value,
    size: PAGE_SIZE,
    username: loginQuery.username || undefined,
    status: loginQuery.status || undefined,
    from: loginQuery.from || undefined,
    to: loginQuery.to || undefined,
  })).data
}

async function loadAi() {
  const filters = {
    courseId: parseId(aiQuery.courseId),
    scene: aiQuery.scene || undefined,
    from: aiQuery.from || undefined,
    to: aiQuery.to || undefined,
  }
  const [usage, aggregate] = await Promise.all([
    fetchAiUsage({ ...filters, page: aiPage.value, size: PAGE_SIZE }),
    fetchAiUsageAggregate(filters),
  ])
  aiUsage.value = usage.data
  aiAggregate.value = aggregate.data
}

async function loadSummary() {
  try {
    summary.value = (await fetchAuditSummary()).data
  } catch {
    // KPI 是辅助视图，失败时保留明细可用性，不覆盖页面错误。
  }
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

function reloadCurrent() {
  void loadSummary()
  void load(activeTab.value)
}

function applyFilter(kind: 'op' | 'login' | 'ai') {
  if (kind === 'op') opPage.value = 1
  else if (kind === 'login') loginPage.value = 1
  else aiPage.value = 1
  reloadCurrent()
}

function badgeClass(status: string | null | undefined): string {
  return { up: 'badge badge-up', down: 'badge badge-down', unknown: 'badge badge-unknown' }[
    toneOf(status)
  ]
}

function operatorOf(row: OperationLogView): string {
  if (row.username) return row.username
  return row.userId != null ? `用户 #${row.userId}` : '未登录 / 系统'
}

const opTotal = computed(() => opLogs.value?.total ?? 0)
const loginTotal = computed(() => loginLogs.value?.total ?? 0)
const aiTotal = computed(() => aiUsage.value?.page.total ?? 0)

onMounted(() => {
  loaded.add('health')
  void loadSummary()
  void loadHealth().catch((e) => {
    error.value = e instanceof Error ? e.message : '加载失败'
  })
})
</script>

<template>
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
          <span :class="badgeClass(dep.status)">{{ dep.status }}</span>
        </div>
        <span class="placeholder-hint">{{ dep.detail ?? '—' }}</span>
      </div>
    </div>
  </section>

  <!-- 操作日志 -->
  <section v-if="activeTab === 'operation'" class="panel">
    <h2 class="panel-title">操作日志</h2>
    <AuditKpiCards :kpi="summary?.operations ?? null" />
    <div class="filter-row">
      <input
        v-model="opQuery.userId"
        class="filter-input narrow"
        type="text"
        inputmode="numeric"
        placeholder="用户 ID"
        @change="applyFilter('op')"
      />
      <select v-model="opQuery.action" class="filter-select" @change="applyFilter('op')">
        <option value="">全部动作</option>
        <option v-for="action in ACTION_OPTIONS" :key="action" :value="action">
          {{ labelOf(ACTION_TEXT, action) }}
        </option>
      </select>
      <select v-model="opQuery.status" class="filter-select" @change="applyFilter('op')">
        <option value="">全部结果</option>
        <option value="SUCCESS">成功</option>
        <option value="FAILED">失败</option>
      </select>
      <input v-model="opQuery.from" type="datetime-local" class="filter-input" @change="applyFilter('op')" />
      <input v-model="opQuery.to" type="datetime-local" class="filter-input" @change="applyFilter('op')" />
      <button class="btn btn-ghost" type="button" @click="reloadCurrent">刷新</button>
    </div>
    <table class="data-table">
      <thead>
        <tr>
          <th>时间</th>
          <th>操作人</th>
          <th>模块 / 动作</th>
          <th>目标</th>
          <th>状态</th>
          <th>耗时</th>
          <th>IP</th>
          <th>错误信息</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="log in opLogs?.records ?? []" :key="log.id">
          <td>{{ log.createdAt ?? '—' }}</td>
          <td>{{ operatorOf(log) }}</td>
          <td>
            <div>{{ log.module ?? '—' }}</div>
            <div class="cell-sub">{{ labelOf(ACTION_TEXT, log.action) }}</div>
          </td>
          <td class="cell-target" :title="log.target ?? ''">{{ log.target ?? '—' }}</td>
          <td><span :class="badgeClass(log.status)">{{ log.status ?? '—' }}</span></td>
          <td>{{ formatDurationMs(log.durationMs) }}</td>
          <td>{{ log.ip ?? '—' }}</td>
          <td class="cell-error" :title="log.errorMsg ?? ''">{{ log.errorMsg ?? '—' }}</td>
        </tr>
        <tr v-if="!(opLogs?.records?.length)">
          <td colspan="8" class="empty">暂无操作日志</td>
        </tr>
      </tbody>
    </table>
    <div class="pager">
      <button class="btn btn-ghost mini" type="button" :disabled="opPage <= 1" @click="opPage--; loadOperation()">上一页</button>
      <span>第 {{ opPage }} / {{ totalPages(opTotal) }} 页 · 共 {{ opTotal }} 条</span>
      <button class="btn btn-ghost mini" type="button" :disabled="opPage >= totalPages(opTotal)" @click="opPage++; loadOperation()">下一页</button>
    </div>
  </section>

  <!-- 登录日志 -->
  <section v-if="activeTab === 'login'" class="panel">
    <h2 class="panel-title">登录日志</h2>
    <AuditKpiCards :kpi="summary?.logins ?? null" />
    <div class="filter-row">
      <input v-model="loginQuery.username" class="filter-input" type="text" placeholder="账号" @change="applyFilter('login')" />
      <select v-model="loginQuery.status" class="filter-select" @change="applyFilter('login')">
        <option value="">全部结果</option>
        <option value="SUCCESS">成功</option>
        <option value="FAILURE">失败</option>
      </select>
      <input v-model="loginQuery.from" type="datetime-local" class="filter-input" @change="applyFilter('login')" />
      <input v-model="loginQuery.to" type="datetime-local" class="filter-input" @change="applyFilter('login')" />
      <button class="btn btn-ghost" type="button" @click="reloadCurrent">刷新</button>
    </div>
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
          <td><span :class="badgeClass(log.loginStatus)">{{ log.loginStatus ?? '—' }}</span></td>
          <td>{{ log.ipAddress ?? '—' }}</td>
          <td class="cell-error">{{ log.failureReason ?? '—' }}</td>
        </tr>
        <tr v-if="!(loginLogs?.records?.length)">
          <td colspan="5" class="empty">暂无登录日志</td>
        </tr>
      </tbody>
    </table>
    <div class="pager">
      <button class="btn btn-ghost mini" type="button" :disabled="loginPage <= 1" @click="loginPage--; loadLogin()">上一页</button>
      <span>第 {{ loginPage }} / {{ totalPages(loginTotal) }} 页 · 共 {{ loginTotal }} 条</span>
      <button class="btn btn-ghost mini" type="button" :disabled="loginPage >= totalPages(loginTotal)" @click="loginPage++; loadLogin()">下一页</button>
    </div>
  </section>

  <!-- AI 用量 -->
  <section v-if="activeTab === 'ai'" class="panel">
    <h2 class="panel-title">AI 用量汇总</h2>
    <AuditKpiCards :kpi="summary?.aiCalls ?? null" />
    <div class="card-grid">
      <div class="placeholder-card">
        <span class="placeholder-hint">输入 token</span>
        <strong>{{ aiUsage?.summary.totalPromptTokens ?? 0 }}</strong>
      </div>
      <div class="placeholder-card">
        <span class="placeholder-hint">输出 token</span>
        <strong>{{ aiUsage?.summary.totalCompletionTokens ?? 0 }}</strong>
      </div>
    </div>

    <div class="filter-row">
      <input
        v-model="aiQuery.courseId"
        class="filter-input narrow"
        type="text"
        inputmode="numeric"
        placeholder="课程 ID"
        @change="applyFilter('ai')"
      />
      <select v-model="aiQuery.scene" class="filter-select" @change="applyFilter('ai')">
        <option value="">全部场景</option>
        <option v-for="scene in AI_SCENE_OPTIONS" :key="scene" :value="scene">
          {{ labelOf(AI_SCENE_TEXT, scene) }}
        </option>
      </select>
      <input v-model="aiQuery.from" type="datetime-local" class="filter-input" @change="applyFilter('ai')" />
      <input v-model="aiQuery.to" type="datetime-local" class="filter-input" @change="applyFilter('ai')" />
      <button class="btn btn-ghost" type="button" @click="reloadCurrent">刷新</button>
    </div>

    <div v-if="aiAggregate?.daily.length" class="aggregate-block">
      <h3 class="aggregate-title">按日趋势</h3>
      <UsageTrendChart :daily="aiAggregate.daily" />
    </div>

    <div class="aggregate-grid">
      <div class="aggregate-block">
        <h3 class="aggregate-title">按课程</h3>
        <table class="data-table">
          <thead>
            <tr>
              <th>课程</th>
              <th>调用</th>
              <th>成功 / 失败</th>
              <th>输入 / 输出 token</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in aiAggregate?.byCourse ?? []" :key="row.key">
              <td>{{ row.label }}</td>
              <td>{{ row.calls }}</td>
              <td>{{ row.successCalls }} / {{ row.failedCalls }}</td>
              <td>{{ row.promptTokens }} / {{ row.completionTokens }}</td>
            </tr>
            <tr v-if="!(aiAggregate?.byCourse.length)">
              <td colspan="4" class="empty">暂无调用</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="aggregate-block">
        <h3 class="aggregate-title">按场景</h3>
        <table class="data-table">
          <thead>
            <tr>
              <th>场景</th>
              <th>调用</th>
              <th>成功 / 失败</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in aiAggregate?.byScene ?? []" :key="row.key">
              <td>{{ labelOf(AI_SCENE_TEXT, row.key) }}</td>
              <td>{{ row.calls }}</td>
              <td>{{ row.successCalls }} / {{ row.failedCalls }}</td>
            </tr>
            <tr v-if="!(aiAggregate?.byScene.length)">
              <td colspan="3" class="empty">暂无调用</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <h3 class="aggregate-title">调用明细</h3>
    <table class="data-table usage-table">
      <thead>
        <tr>
          <th>时间</th>
          <th>场景</th>
          <th>课程</th>
          <th>提供方 / 模型</th>
          <th>输入 / 输出 token</th>
          <th>耗时</th>
          <th>结果</th>
          <th>错误信息</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="log in aiUsage?.page.records ?? []" :key="log.id">
          <td>{{ log.createdAt ?? '—' }}</td>
          <td>{{ labelOf(AI_SCENE_TEXT, log.scene) }}</td>
          <td>{{ log.courseId != null ? `#${log.courseId}` : '—' }}</td>
          <td>
            <div>{{ log.provider ?? '—' }}</div>
            <div class="cell-sub">{{ log.model ?? '—' }}</div>
          </td>
          <td>{{ log.promptTokens ?? 0 }} / {{ log.completionTokens ?? 0 }}</td>
          <td>{{ formatDurationMs(log.durationMs) }}</td>
          <td><span :class="log.success === 1 ? 'badge badge-up' : 'badge badge-down'">{{ log.success === 1 ? '成功' : '失败' }}</span></td>
          <td class="cell-error" :title="log.errorMsg ?? ''">{{ log.errorMsg ?? '—' }}</td>
        </tr>
        <tr v-if="!(aiUsage?.page.records?.length)">
          <td colspan="8" class="empty">暂无 AI 调用记录</td>
        </tr>
      </tbody>
    </table>
    <div class="pager">
      <button class="btn btn-ghost mini" type="button" :disabled="aiPage <= 1" @click="aiPage--; loadAi()">上一页</button>
      <span>第 {{ aiPage }} / {{ totalPages(aiTotal) }} 页 · 共 {{ aiTotal }} 条</span>
      <button class="btn btn-ghost mini" type="button" :disabled="aiPage >= totalPages(aiTotal)" @click="aiPage++; loadAi()">下一页</button>
    </div>
  </section>

  <!-- 系统配置 -->
  <section v-if="activeTab === 'config'" class="panel">
    <h2 class="panel-title">系统配置</h2>
    <p v-if="!configs.length" class="empty">暂无系统配置</p>
    <section v-for="group in configGroups" :key="group.name" class="config-group">
      <h3 class="config-group-title">{{ group.name }}</h3>
      <table class="data-table">
        <thead>
          <tr>
            <th>配置键</th>
            <th>类型</th>
            <th>说明</th>
            <th>值</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in group.items" :key="item.configKey">
            <td>{{ item.configKey }}</td>
            <td>{{ item.configType ?? '—' }}</td>
            <td>{{ item.description ?? '—' }}</td>
            <td>{{ item.value ?? '••••' }}</td>
          </tr>
        </tbody>
      </table>
    </section>
  </section>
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
  color: var(--text-ghost);
  cursor: pointer;
  transition: var(--transition);
}

.tab-btn:hover {
  color: var(--text-on-hover);
  background: var(--color-panel-hover);
}

.tab-btn.active {
  background: var(--color-indigo);
  border-color: var(--color-indigo);
  color: #ffffff;
}

.filter-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: var(--spacing-12);
}

.filter-input,
.filter-select {
  height: 36px;
  padding: 0 12px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  font-size: 13px;
  font-family: var(--font-sans);
  background: var(--color-panel);
  color: var(--text-primary);
}

.filter-input.narrow {
  width: 120px;
}

.cell-sub {
  font-size: 11px;
  color: var(--text-faint);
}

.cell-target {
  max-width: 220px;
}

.cell-error {
  max-width: 220px;
  color: var(--text-muted);
}

.usage-table {
  margin-top: var(--spacing-16);
}

.pager {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: var(--spacing-12);
  font-size: 12px;
  color: var(--text-muted);
}

.mini {
  height: 28px;
  padding: 0 10px;
  font-size: 12px;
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

.aggregate-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--spacing-16);
  margin-top: var(--spacing-16);
}

.aggregate-block {
  min-width: 0;
  margin-top: var(--spacing-16);
}

.aggregate-grid .aggregate-block {
  margin-top: 0;
}

.aggregate-title {
  margin: 0 0 var(--spacing-8);
  font-size: 13px;
  font-weight: 600;
  color: var(--text-muted);
}

@media (max-width: 900px) {
  .aggregate-grid {
    grid-template-columns: 1fr;
  }
}

.config-group + .config-group {
  margin-top: var(--spacing-16);
}

.config-group-title {
  margin: 0 0 var(--spacing-8);
  font-size: 13px;
  font-weight: 600;
  color: var(--text-muted);
}

.empty {
  color: var(--text-faint);
  text-align: center;
  padding: 24px 0;
}
</style>
