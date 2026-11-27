<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import {
  changeKgNodeStatus,
  createKgNode,
  createKgRelation,
  deleteKgNode,
  deleteKgRelation,
  fetchKgNodes,
  fetchKgRelations,
  mergeKgNodes,
  updateKgNode,
  updateKgRelation,
} from '@/api/kg'
import { fetchCourses } from '@/api/course'
import Modal from '@/components/Modal.vue'
import type { CourseView, KgNodeView, KgRelationView } from '@/api/types'

const NODE_TYPE_TEXT: Record<string, string> = {
  COURSE: '课程',
  CHAPTER: '章节',
  CONCEPT: '知识点',
  SUB_CONCEPT: '子知识点',
}
const RELATION_TEXT: Record<string, string> = {
  CONTAINS: '包含',
  PRECEDES: '前驱',
  SIBLING: '并列',
  RELATED: '关联',
}
const STATUS_TEXT: Record<string, string> = {
  CANDIDATE: '候选',
  PENDING: '待校验',
  APPROVED: '已确认',
}
const NODE_TYPES = ['COURSE', 'CHAPTER', 'CONCEPT', 'SUB_CONCEPT']
const RELATION_TYPES = ['CONTAINS', 'PRECEDES', 'SIBLING', 'RELATED']

interface NodeForm {
  name: string
  type: string
  definition: string
  aliasesText: string
  chapter: string
}

interface RelationForm {
  source: string
  target: string
  type: string
  rawLabel: string
  confidence: string
}

const courses = ref<CourseView[]>([])
const courseId = ref<number | null>(null)
const nodes = ref<KgNodeView[]>([])
const relations = ref<KgRelationView[]>([])

const loading = ref(false)
const error = ref('')
const submitting = ref(false)

const keyword = ref('')
const filterType = ref('')
const filterChapter = ref('')
const filterStatus = ref('')
const filterRelType = ref('')

/* 节点表单弹窗 */
const nodeFormOpen = ref(false)
const editingNode = ref<KgNodeView | null>(null)
const nodeForm = ref<NodeForm>(blankNodeForm())

/* 合并弹窗 */
const mergeOpen = ref(false)
const mergePrimary = ref('')
const mergeDuplicates = ref<string[]>([])

/* 关系表单弹窗 */
const relFormOpen = ref(false)
const editingRelation = ref<KgRelationView | null>(null)
const relForm = ref<RelationForm>(blankRelationForm())

function blankNodeForm(): NodeForm {
  return { name: '', type: 'CONCEPT', definition: '', aliasesText: '', chapter: '' }
}

function blankRelationForm(): RelationForm {
  return { source: '', target: '', type: 'RELATED', rawLabel: '', confidence: '' }
}

const chapterOptions = computed(() => {
  const set = new Set<string>()
  for (const node of nodes.value) if (node.chapter) set.add(node.chapter)
  return [...set].sort((a, b) => a.localeCompare(b, 'zh-Hans-CN'))
})

const filteredNodes = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  return nodes.value.filter((node) => {
    if (filterType.value && node.type !== filterType.value) return false
    if (filterChapter.value && node.chapter !== filterChapter.value) return false
    if (filterStatus.value && node.status !== filterStatus.value) return false
    if (!kw) return true
    const inAlias = node.aliases.some((alias) => alias.toLowerCase().includes(kw))
    return node.name.toLowerCase().includes(kw) || inAlias
  })
})

const relationRows = computed(() =>
  relations.value
    .filter((rel) => !filterRelType.value || rel.type === filterRelType.value)
    .map((rel) => ({
      ...rel,
      typeText: RELATION_TEXT[rel.type] ?? rel.type,
    })),
)

/* -------------------------------- 数据加载 -------------------------------- */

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
    const [nodeResp, relResp] = await Promise.all([
      fetchKgNodes(courseId.value),
      fetchKgRelations(courseId.value),
    ])
    nodes.value = nodeResp.data.nodes ?? []
    relations.value = relResp.data.relations ?? []
  } catch (e) {
    error.value = e instanceof Error ? e.message : '图谱数据加载失败，请稍后重试'
    nodes.value = []
    relations.value = []
  } finally {
    loading.value = false
  }
}

watch(courseId, () => {
  keyword.value = ''
  filterType.value = ''
  filterChapter.value = ''
  filterStatus.value = ''
  filterRelType.value = ''
  void loadGraph()
})

/* -------------------------------- 节点维护 -------------------------------- */

function openCreateNode() {
  editingNode.value = null
  nodeForm.value = blankNodeForm()
  nodeFormOpen.value = true
}

function openEditNode(node: KgNodeView) {
  editingNode.value = node
  nodeForm.value = {
    name: node.name,
    type: node.type,
    definition: node.definition ?? '',
    aliasesText: node.aliases.join('，'),
    chapter: node.chapter ?? '',
  }
  nodeFormOpen.value = true
}

function splitAliases(text: string): string[] {
  return text
    .split(/[,，、\n]/)
    .map((item) => item.trim())
    .filter(Boolean)
}

async function submitNode() {
  const name = nodeForm.value.name.trim()
  if (!name || courseId.value == null) return
  submitting.value = true
  error.value = ''
  try {
    const aliases = splitAliases(nodeForm.value.aliasesText)
    if (editingNode.value) {
      await updateKgNode(courseId.value, editingNode.value.name, {
        newName: name,
        definition: nodeForm.value.definition.trim() || null,
        aliases,
        chapter: nodeForm.value.chapter.trim() || null,
      })
    } else {
      await createKgNode(courseId.value, {
        name,
        definition: nodeForm.value.definition.trim() || null,
        type: nodeForm.value.type,
        aliases,
        chapter: nodeForm.value.chapter.trim() || null,
      })
    }
    nodeFormOpen.value = false
    await loadGraph()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '保存知识点失败'
  } finally {
    submitting.value = false
  }
}

async function removeNode(node: KgNodeView) {
  if (courseId.value == null) return
  if (!window.confirm(`确定删除知识点「${node.name}」吗？其关联关系将一并移除，删除后不可恢复。`)) return
  error.value = ''
  try {
    await deleteKgNode(courseId.value, node.name)
    await loadGraph()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '删除知识点失败'
  }
}

async function changeStatus(node: KgNodeView, status: string) {
  if (courseId.value == null) return
  error.value = ''
  try {
    await changeKgNodeStatus(courseId.value, node.name, { status })
    await loadGraph()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '状态流转失败'
  }
}

/* -------------------------------- 合并 -------------------------------- */

function openMerge() {
  mergePrimary.value = ''
  mergeDuplicates.value = []
  mergeOpen.value = true
}

function toggleDuplicate(name: string) {
  const idx = mergeDuplicates.value.indexOf(name)
  if (idx === -1) mergeDuplicates.value.push(name)
  else mergeDuplicates.value.splice(idx, 1)
}

async function submitMerge() {
  if (courseId.value == null || !mergePrimary.value || mergeDuplicates.value.length === 0) return
  submitting.value = true
  error.value = ''
  try {
    await mergeKgNodes(courseId.value, {
      primary: mergePrimary.value,
      duplicates: mergeDuplicates.value,
    })
    mergeOpen.value = false
    await loadGraph()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '合并知识点失败'
  } finally {
    submitting.value = false
  }
}

/* -------------------------------- 关系维护 -------------------------------- */

function openCreateRelation(source?: string) {
  editingRelation.value = null
  relForm.value = { ...blankRelationForm(), source: source ?? '' }
  relFormOpen.value = true
}

function openEditRelation(rel: KgRelationView) {
  editingRelation.value = rel
  relForm.value = {
    source: rel.source,
    target: rel.target,
    type: rel.type,
    rawLabel: rel.raw_label ?? '',
    confidence: rel.confidence == null ? '' : String(rel.confidence),
  }
  relFormOpen.value = true
}

async function submitRelation() {
  const { source, target, type, rawLabel, confidence } = relForm.value
  if (courseId.value == null || !source || !target || source === target) return
  submitting.value = true
  error.value = ''
  const payload = {
    source,
    target,
    type,
    rawLabel: rawLabel.trim() || null,
    confidence: confidence === '' ? null : Number(confidence),
  }
  try {
    if (editingRelation.value) await updateKgRelation(courseId.value, payload)
    else await createKgRelation(courseId.value, payload)
    relFormOpen.value = false
    await loadGraph()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '保存关系失败'
  } finally {
    submitting.value = false
  }
}

async function removeRelation(rel: KgRelationView) {
  if (courseId.value == null) return
  if (!window.confirm(`确定移除关系「${rel.source} → ${rel.target}」吗？`)) return
  error.value = ''
  try {
    await deleteKgRelation(courseId.value, rel.source, rel.target)
    await loadGraph()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '移除关系失败'
  }
}

onMounted(() => {
  void loadCourses().then(() => loadGraph())
})
</script>

<template>
  <section class="kgm">
    <header class="kgm-toolbar">
      <label class="scope-field">
        <span class="field-label">课程</span>
        <select v-model.number="courseId" class="scope-select">
          <option v-for="course in courses" :key="course.id" :value="course.id">
            {{ course.name }}（{{ course.code }}）
          </option>
        </select>
      </label>
      <span class="stat-chip">{{ nodes.length }} 节点 · {{ relations.length }} 关系</span>
      <button class="btn btn-ghost" type="button" :disabled="loading" @click="loadGraph">
        {{ loading ? '加载中…' : '重载' }}
      </button>
    </header>

    <p v-if="error" class="form-error">{{ error }}</p>

    <!-- 知识点 -->
    <section class="panel">
      <header class="panel-head">
        <h2 class="panel-title">知识点（{{ filteredNodes.length }}）</h2>
        <div class="head-actions">
          <button class="btn btn-ghost" type="button" :disabled="courseId == null" @click="openMerge">合并同义知识点</button>
          <button class="btn btn-primary" type="button" :disabled="courseId == null" @click="openCreateNode">新建知识点</button>
        </div>
      </header>

      <div class="filter-row">
        <input v-model="keyword" class="filter-input" type="text" placeholder="按名称 / 别名搜索" />
        <select v-model="filterType" class="filter-select">
          <option value="">全部类型</option>
          <option v-for="t in NODE_TYPES" :key="t" :value="t">{{ NODE_TYPE_TEXT[t] }}</option>
        </select>
        <select v-model="filterChapter" class="filter-select">
          <option value="">全部章节</option>
          <option v-for="chapter in chapterOptions" :key="chapter" :value="chapter">{{ chapter }}</option>
        </select>
        <select v-model="filterStatus" class="filter-select">
          <option value="">全部状态</option>
          <option value="CANDIDATE">候选</option>
          <option value="PENDING">待校验</option>
          <option value="APPROVED">已确认</option>
        </select>
      </div>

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
          <tr v-for="node in filteredNodes" :key="node.name">
            <td>
              <div class="node-name">{{ node.name }}</div>
              <div v-if="node.aliases.length" class="node-alias">{{ node.aliases.join('、') }}</div>
            </td>
            <td>{{ NODE_TYPE_TEXT[node.type] ?? node.type }}</td>
            <td>{{ node.chapter ?? '—' }}</td>
            <td>
              <span class="badge" :class="node.status === 'APPROVED' ? 'badge-up' : 'badge-unknown'">
                {{ STATUS_TEXT[node.status] ?? node.status }}
              </span>
            </td>
            <td class="cell-desc">{{ node.definition ?? '—' }}</td>
            <td class="cell-source" :title="node.provenance?.evidence ?? ''">
              <div>{{ node.provenance?.doc ?? '—' }}</div>
              <div v-if="node.provenance?.section" class="node-alias">{{ node.provenance.section }}</div>
            </td>
            <td class="cell-actions">
              <button class="btn btn-ghost mini" type="button" @click="openEditNode(node)">编辑</button>
              <button class="btn btn-ghost mini" type="button" @click="openCreateRelation(node.name)">关联</button>
              <button
                v-if="node.status !== 'APPROVED'"
                class="btn btn-ghost mini"
                type="button"
                @click="changeStatus(node, 'APPROVED')"
              >
                确认通过
              </button>
              <button
                v-else
                class="btn btn-ghost mini"
                type="button"
                @click="changeStatus(node, 'PENDING')"
              >
                退回待校验
              </button>
              <button class="btn btn-ghost mini danger" type="button" @click="removeNode(node)">删除</button>
            </td>
          </tr>
          <tr v-if="!filteredNodes.length">
            <td colspan="7" class="empty">暂无知识点</td>
          </tr>
        </tbody>
      </table>
    </section>

    <!-- 关系 -->
    <section class="panel">
      <header class="panel-head">
        <h2 class="panel-title">关系（{{ relationRows.length }}）</h2>
        <button class="btn btn-primary" type="button" :disabled="courseId == null" @click="openCreateRelation()">新增关系</button>
      </header>
      <div class="filter-row">
        <select v-model="filterRelType" class="filter-select">
          <option value="">全部关系类型</option>
          <option v-for="t in RELATION_TYPES" :key="t" :value="t">{{ RELATION_TEXT[t] }}</option>
        </select>
      </div>
      <table class="data-table">
        <thead>
          <tr>
            <th>起点</th>
            <th>关系</th>
            <th>终点</th>
            <th>原始标注</th>
            <th>置信度</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="rel in relationRows" :key="`${rel.source}-${rel.target}-${rel.type}`">
            <td>{{ rel.source }}</td>
            <td><span class="badge badge-unknown">{{ rel.typeText }}</span></td>
            <td>{{ rel.target }}</td>
            <td>{{ rel.raw_label ?? '—' }}</td>
            <td>{{ rel.confidence == null ? '—' : rel.confidence }}</td>
            <td class="cell-actions">
              <button class="btn btn-ghost mini" type="button" @click="openEditRelation(rel)">编辑</button>
              <button class="btn btn-ghost mini danger" type="button" @click="removeRelation(rel)">删除</button>
            </td>
          </tr>
          <tr v-if="!relationRows.length">
            <td colspan="6" class="empty">暂无关系</td>
          </tr>
        </tbody>
      </table>
    </section>

    <!-- 节点表单 -->
    <Modal :open="nodeFormOpen" :title="editingNode ? '编辑知识点' : '新建知识点'" @update:open="nodeFormOpen = $event">
      <div class="form-grid">
        <label class="field">
          <span class="field-label">名称 *</span>
          <input v-model="nodeForm.name" class="form-input" type="text" maxlength="200" />
        </label>
        <label class="field">
          <span class="field-label">类型</span>
          <select v-model="nodeForm.type" class="form-input">
            <option v-for="t in NODE_TYPES" :key="t" :value="t">{{ NODE_TYPE_TEXT[t] }}</option>
          </select>
        </label>
        <label class="field">
          <span class="field-label">所属章节</span>
          <input v-model="nodeForm.chapter" class="form-input" type="text" placeholder="章节名称（可选）" />
        </label>
        <label class="field">
          <span class="field-label">别名（逗号分隔）</span>
          <input v-model="nodeForm.aliasesText" class="form-input" type="text" />
        </label>
        <label class="field field-wide">
          <span class="field-label">定义 / 描述</span>
          <textarea v-model="nodeForm.definition" class="form-input" rows="4"></textarea>
        </label>
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="nodeFormOpen = false">取消</button>
        <button class="btn btn-primary" type="button" :disabled="submitting || !nodeForm.name.trim()" @click="submitNode">
          {{ submitting ? '保存中…' : '保存' }}
        </button>
      </template>
    </Modal>

    <!-- 合并 -->
    <Modal :open="mergeOpen" title="合并同义 / 重复知识点" width="520px" @update:open="mergeOpen = $event">
      <label class="field">
        <span class="field-label">保留为主的知识点</span>
        <select v-model="mergePrimary" class="form-input">
          <option value="">选择主知识点</option>
          <option v-for="node in nodes" :key="node.name" :value="node.name">{{ node.name }}</option>
        </select>
      </label>
      <div class="field">
        <span class="field-label">待合并进主知识点的重复项</span>
        <div class="merge-list">
          <label v-for="node in nodes" :key="node.name" class="merge-item">
            <input
              type="checkbox"
              :checked="mergeDuplicates.includes(node.name)"
              :disabled="node.name === mergePrimary"
              @change="toggleDuplicate(node.name)"
            />
            <span>{{ node.name }}</span>
          </label>
        </div>
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="mergeOpen = false">取消</button>
        <button
          class="btn btn-primary"
          type="button"
          :disabled="submitting || !mergePrimary || !mergeDuplicates.length"
          @click="submitMerge"
        >
          {{ submitting ? '合并中…' : '合并' }}
        </button>
      </template>
    </Modal>

    <!-- 关系表单 -->
    <Modal :open="relFormOpen" title="关系维护" width="520px" @update:open="relFormOpen = $event">
      <div class="form-grid">
        <label class="field">
          <span class="field-label">起点 *</span>
          <select v-model="relForm.source" class="form-input" :disabled="!!editingRelation">
            <option value="">选择知识点</option>
            <option v-for="node in nodes" :key="node.name" :value="node.name">{{ node.name }}</option>
          </select>
        </label>
        <label class="field">
          <span class="field-label">终点 *</span>
          <select v-model="relForm.target" class="form-input" :disabled="!!editingRelation">
            <option value="">选择知识点</option>
            <option v-for="node in nodes" :key="node.name" :value="node.name">{{ node.name }}</option>
          </select>
        </label>
        <label class="field">
          <span class="field-label">关系类型</span>
          <select v-model="relForm.type" class="form-input">
            <option v-for="t in RELATION_TYPES" :key="t" :value="t">{{ RELATION_TEXT[t] }}</option>
          </select>
        </label>
        <label class="field">
          <span class="field-label">原始标注（留痕）</span>
          <input v-model="relForm.rawLabel" class="form-input" type="text" />
        </label>
        <label class="field">
          <span class="field-label">置信度（0–1，可选）</span>
          <input v-model="relForm.confidence" class="form-input" type="number" min="0" max="1" step="0.1" />
        </label>
      </div>
      <template #footer>
        <button class="btn btn-ghost" type="button" @click="relFormOpen = false">取消</button>
        <button
          class="btn btn-primary"
          type="button"
          :disabled="submitting || !relForm.source || !relForm.target || relForm.source === relForm.target"
          @click="submitRelation"
        >
          {{ submitting ? '保存中…' : '保存' }}
        </button>
      </template>
    </Modal>
  </section>
</template>

<style scoped>
.kgm {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-16);
}

.kgm-toolbar {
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

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--spacing-12);
  margin-bottom: var(--spacing-12);
}

.head-actions {
  display: flex;
  gap: 8px;
}

.filter-row {
  display: flex;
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

.filter-input {
  min-width: 200px;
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

.danger {
  color: var(--color-red, #e5484d);
}

.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--spacing-12);
}

.field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.field-wide {
  grid-column: span 2;
}

.form-input {
  height: 36px;
  padding: 0 12px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  font-size: 13px;
  font-family: var(--font-sans);
  background: var(--color-panel);
  color: var(--text-primary);
}

textarea.form-input {
  height: auto;
  padding: 10px 12px;
  line-height: 1.6;
  resize: vertical;
}

.merge-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: 220px;
  overflow-y: auto;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  padding: 10px 12px;
}

.merge-item {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--text-ghost);
}

.empty {
  color: var(--text-faint);
  text-align: center;
  padding: 24px 0;
}
</style>
