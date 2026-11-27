<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { changeKgNodeStatus, fetchKgNodes } from '@/api/kg'
import { fetchCourses } from '@/api/course'
import type { CourseView, KgNodeView } from '@/api/types'

const NODE_TYPE_TEXT: Record<string, string> = {
  COURSE: '课程',
  CHAPTER: '章节',
  CONCEPT: '知识点',
  SUB_CONCEPT: '子知识点',
}
const STATUS_TEXT: Record<string, string> = {
  CANDIDATE: '候选',
  PENDING: '待校验',
  APPROVED: '已确认',
}

const courses = ref<CourseView[]>([])
const courseId = ref<number | null>(null)
const nodes = ref<KgNodeView[]>([])
const loading = ref(false)
const error = ref('')
const actingName = ref('')

/** 待审队列：候选与待校验状态，已确认节点不进入抽检列表。 */
const pendingNodes = computed(() =>
  nodes.value.filter((node) => node.status === 'CANDIDATE' || node.status === 'PENDING'),
)

async function loadCourses() {
  try {
    const resp = await fetchCourses()
    courses.value = resp.data
    if (courseId.value == null && courses.value.length > 0) courseId.value = courses.value[0].id
  } catch (e) {
    error.value = e instanceof Error ? e.message : '课程列表加载失败'
  }
}

async function loadGraph() {
  if (courseId.value == null) return
  loading.value = true
  error.value = ''
  try {
    const resp = await fetchKgNodes(courseId.value)
    nodes.value = resp.data.nodes ?? []
  } catch (e) {
    error.value = e instanceof Error ? e.message : '待审知识点加载失败，请稍后重试'
    nodes.value = []
  } finally {
    loading.value = false
  }
}

watch(courseId, () => void loadGraph())

async function review(node: KgNodeView, status: string) {
  if (courseId.value == null) return
  actingName.value = node.name
  error.value = ''
  try {
    await changeKgNodeStatus(courseId.value, node.name, { status })
    await loadGraph()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '状态流转失败'
  } finally {
    actingName.value = ''
  }
}

onMounted(() => {
  void loadCourses().then(() => loadGraph())
})
</script>

<template>
  <section class="review">
    <header class="review-toolbar">
      <label class="scope-field">
        <span class="field-label">课程</span>
        <select v-model.number="courseId" class="scope-select">
          <option v-for="course in courses" :key="course.id" :value="course.id">
            {{ course.name }}（{{ course.code }}）
          </option>
        </select>
      </label>
      <span class="stat-chip">待审 {{ pendingNodes.length }} 项</span>
      <button class="btn btn-ghost" type="button" :disabled="loading" @click="loadGraph">
        {{ loading ? '加载中…' : '刷新' }}
      </button>
    </header>

    <p v-if="error" class="form-error">{{ error }}</p>

    <section class="panel">
      <h2 class="panel-title">候选 / 待校验知识点</h2>
      <p class="review-hint">抽检自动抽取结果：确认通过后转为正式图谱内容；描述或归属有误的，可退回待校验，再到「知识点与图谱」中修正。</p>
      <table class="data-table">
        <thead>
          <tr>
            <th>名称</th>
            <th>类型</th>
            <th>章节</th>
            <th>状态</th>
            <th>定义</th>
            <th>出处</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="node in pendingNodes" :key="node.name">
            <td>
              <div class="node-name">{{ node.name }}</div>
              <div v-if="node.aliases.length" class="node-alias">{{ node.aliases.join('、') }}</div>
            </td>
            <td>{{ NODE_TYPE_TEXT[node.type] ?? node.type }}</td>
            <td>{{ node.chapter ?? '—' }}</td>
            <td><span class="badge badge-unknown">{{ STATUS_TEXT[node.status] ?? node.status }}</span></td>
            <td class="cell-desc">{{ node.definition ?? '—' }}</td>
            <td class="cell-source">{{ node.provenance?.doc ?? '—' }}</td>
            <td class="cell-actions">
              <button
                class="btn btn-ghost mini"
                type="button"
                :disabled="actingName === node.name"
                @click="review(node, 'APPROVED')"
              >
                确认通过
              </button>
              <button
                class="btn btn-ghost mini"
                type="button"
                :disabled="actingName === node.name"
                @click="review(node, 'PENDING')"
              >
                退回待校验
              </button>
            </td>
          </tr>
          <tr v-if="!pendingNodes.length">
            <td colspan="7" class="empty">暂无待审知识点</td>
          </tr>
        </tbody>
      </table>
    </section>
  </section>
</template>

<style scoped>
.review {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-16);
}

.review-toolbar {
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
  flex: 1;
  font-size: 12px;
  color: var(--text-muted);
}

.review-hint {
  margin: 0 0 var(--spacing-12);
  font-size: 12px;
  line-height: 1.7;
  color: var(--text-faint);
}

.node-name {
  font-weight: 600;
}

.node-alias {
  font-size: 11px;
  color: var(--text-faint);
  margin-top: 2px;
}

.cell-desc {
  max-width: 260px;
  color: var(--text-ghost);
}

.cell-source {
  color: var(--text-muted);
  max-width: 160px;
}

.cell-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.mini {
  height: 28px;
  padding: 0 10px;
  font-size: 12px;
}

.empty {
  color: var(--text-faint);
  text-align: center;
  padding: 24px 0;
}
</style>
