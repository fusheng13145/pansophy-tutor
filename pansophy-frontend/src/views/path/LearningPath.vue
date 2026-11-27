<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { fetchCourses } from '@/api/course'
import { fetchKgNodes } from '@/api/kg'
import { fetchMyPath, generatePath, updatePathNodeStatus } from '@/api/path'
import type { CourseView, KgNodeView, PathPlanView } from '@/api/types'
import { NODE_TYPE_TEXT, labelOf } from '@/kg/labels'
import { useUserStore } from '@/stores/user'

const LEARN_STATUS_TEXT: Record<string, string> = {
  NOT_STARTED: '未学',
  LEARNING: '进行中',
  LEARNED: '已学',
}

const LEARN_STATUS_OPTIONS = ['NOT_STARTED', 'LEARNING', 'LEARNED'] as const

const userStore = useUserStore()
const isStudent = computed(() => userStore.role === 'STUDENT')

const courses = ref<CourseView[]>([])
const courseId = ref<number | null>(null)
const graphNodes = ref<KgNodeView[]>([])
const target = ref('')

const plan = ref<PathPlanView | null>(null)
const loading = ref(false)
const error = ref('')
const selectedRef = ref<string | null>(null)

/* -------------------------------- 派生数据 -------------------------------- */

const targetOptions = computed(() =>
  graphNodes.value.map((node) => ({
    name: node.name,
    type: node.type,
  })),
)

const learnedCount = computed(() =>
  (plan.value?.nodes ?? []).filter((n) => n.learnStatus === 'LEARNED').length,
)

/* -------------------------------- 数据加载 -------------------------------- */

async function loadCourses() {
  try {
    const resp = await fetchCourses()
    courses.value = resp.data
    if (courseId.value == null && courses.value.length > 0) {
      courseId.value = courses.value[0].id
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : '课程列表加载失败'
  }
}

async function loadGraphNodes() {
  if (courseId.value == null) return
  try {
    const resp = await fetchKgNodes(courseId.value)
    graphNodes.value = resp.data.nodes ?? []
  } catch (e) {
    graphNodes.value = []
    error.value = e instanceof Error ? e.message : '知识点列表加载失败'
  }
}

async function loadMyPath() {
  if (!isStudent.value || courseId.value == null) return
  try {
    const resp = await fetchMyPath(courseId.value)
    plan.value = resp.data
  } catch (e) {
    plan.value = null
    error.value = e instanceof Error ? e.message : '学习路径加载失败'
  }
}

async function generate() {
  if (courseId.value == null || !target.value) return
  loading.value = true
  error.value = ''
  try {
    const resp = await generatePath(courseId.value, target.value)
    plan.value = resp.data
    selectedRef.value = null
  } catch (e) {
    error.value = e instanceof Error ? e.message : '路径规划失败，请稍后重试'
  } finally {
    loading.value = false
  }
}

async function setStatus(nodeRef: string, status: string) {
  if (courseId.value == null || !isStudent.value) return
  try {
    await updatePathNodeStatus(courseId.value, nodeRef, status)
    const node = plan.value?.nodes.find((n) => n.nodeRef === nodeRef)
    if (node) node.learnStatus = status
  } catch (e) {
    error.value = e instanceof Error ? e.message : '学习状态更新失败'
  }
}

function toggleDetail(nodeRef: string) {
  selectedRef.value = selectedRef.value === nodeRef ? null : nodeRef
}

watch(courseId, () => {
  target.value = ''
  plan.value = null
  selectedRef.value = null
  void loadGraphNodes().then(() => loadMyPath())
})

onMounted(() => {
  void loadCourses().then(() => loadGraphNodes()).then(() => loadMyPath())
})
</script>

<template>
  <section class="path">
    <header class="path-toolbar">
      <label class="scope-field">
        <span class="field-label">课程</span>
        <select v-model.number="courseId" class="scope-select">
          <option v-for="course in courses" :key="course.id" :value="course.id">
            {{ course.name }}（{{ course.code }}）
          </option>
        </select>
      </label>
      <label class="scope-field">
        <span class="field-label">目标知识点</span>
        <select v-model="target" class="scope-select">
          <option :value="''">请选择目标知识点</option>
          <option v-for="option in targetOptions" :key="option.name" :value="option.name">
            {{ option.name }}（{{ labelOf(NODE_TYPE_TEXT, option.type) }}）
          </option>
        </select>
      </label>
      <button class="btn btn-primary" type="button" :disabled="loading || !target" @click="generate">
        {{ loading ? '规划中…' : isStudent ? '生成学习路径' : '预览学习路径' }}
      </button>
      <span v-if="plan?.matched" class="stat-chip">
        共 {{ plan.nodes.length }} 个节点 · 已学 {{ learnedCount }} 个
      </span>
    </header>

    <p v-if="error" class="form-error">{{ error }}</p>

    <div v-if="!plan || (!plan.matched && plan.nodes.length === 0)" class="panel path-empty">
      <b>{{ plan?.message ?? '选择课程与目标知识点后，将按前驱依赖由基础到进阶规划学习路径' }}</b>
      <p>路径依据图谱中真实存在的前驱关系生成；教师视角为只读预览，不记录个人学习状态。</p>
    </div>

    <template v-else>
      <ol class="timeline">
        <li v-for="(node, index) in plan.nodes" :key="node.nodeRef" class="timeline-item" :class="{ open: selectedRef === node.nodeRef }">
          <div class="timeline-main">
            <span class="timeline-index">{{ index + 1 }}</span>
            <div class="timeline-body">
              <div class="timeline-head">
                <button class="peer-btn" type="button" @click="toggleDetail(node.nodeRef)">
                  {{ node.nodeRef }}
                </button>
                <span class="badge badge-unknown">{{ labelOf(NODE_TYPE_TEXT, node.type) }}</span>
                <span v-if="node.chapter" class="badge badge-unknown">{{ node.chapter }}</span>
                <span class="badge" :class="node.learnStatus === 'LEARNED' ? 'badge-up' : 'badge-unknown'">
                  {{ LEARN_STATUS_TEXT[node.learnStatus] ?? node.learnStatus }}
                </span>
              </div>

              <div v-if="selectedRef === node.nodeRef" class="timeline-detail">
                <p v-if="node.definition" class="detail-desc">{{ node.definition }}</p>
                <p v-else class="kg-hint">该知识点暂无定义描述。</p>
                <div v-if="node.aliases?.length" class="detail-aliases">
                  <span class="field-label">别名</span>
                  <div class="alias-tags">
                    <span v-for="alias in node.aliases" :key="alias" class="alias-tag">{{ alias }}</span>
                  </div>
                </div>
                <div class="timeline-actions">
                  <template v-if="isStudent">
                    <button
                      v-for="option in LEARN_STATUS_OPTIONS"
                      :key="option"
                      type="button"
                      class="btn mini-btn"
                      :class="node.learnStatus === option ? 'btn-primary' : 'btn-ghost'"
                      @click="setStatus(node.nodeRef, option)"
                    >
                      {{ LEARN_STATUS_TEXT[option] }}
                    </button>
                  </template>
                  <router-link class="btn btn-ghost mini-btn" :to="{ name: 'chat', query: { topic: node.nodeRef } }">
                    向助教提问
                  </router-link>
                </div>
              </div>
            </div>
          </div>
        </li>
      </ol>
    </template>
  </section>
</template>

<style scoped>
.path {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-16);
}

.path-toolbar {
  display: flex;
  align-items: end;
  gap: var(--spacing-12);
  flex-wrap: wrap;
}

.scope-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.scope-select {
  height: 36px;
  padding: 0 12px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  font-size: 13px;
  font-family: var(--font-sans);
  background: var(--color-panel);
  color: var(--text-primary);
  min-width: 220px;
}

.stat-chip {
  font-size: 12px;
  color: var(--text-muted);
  align-self: center;
}

.path-empty {
  padding: 48px 16px;
  text-align: center;
  color: var(--text-muted);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.path-empty p {
  margin: 0;
  font-size: 13px;
  color: var(--text-faint);
}

.timeline {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--spacing-12);
}

.timeline-item {
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: var(--color-panel);
}

.timeline-main {
  display: flex;
  gap: var(--spacing-12);
  padding: var(--spacing-12);
}

.timeline-index {
  flex: none;
  width: 26px;
  height: 26px;
  border-radius: 999px;
  background: var(--color-panel-hover);
  color: var(--text-muted);
  font-size: 12px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.timeline-body {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.timeline-head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.timeline-detail {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-12);
}

.detail-desc {
  margin: 0;
  font-size: 13px;
  line-height: 1.7;
  color: var(--text-ghost);
  background: var(--color-panel-hover);
  border-radius: var(--radius);
  padding: 10px 12px;
}

.detail-aliases {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.alias-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.alias-tag {
  border: 1px solid var(--color-border);
  border-radius: 999px;
  padding: 2px 10px;
  font-size: 11.5px;
  color: var(--text-muted);
}

.timeline-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.mini-btn {
  height: 28px;
  padding: 0 10px;
  font-size: 12px;
}
</style>
