<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { fetchKgNodes, fetchKgRelations } from '@/api/kg'
import { fetchCourses } from '@/api/course'
import type { CourseView, KgNodeView, KgRelationView } from '@/api/types'
import {
  KG_STATUS_TEXT,
  NODE_CATEGORIES,
  NODE_TYPE_TEXT,
  RELATION_TEXT,
} from '@/kg/labels'
import { groupPeers } from '@/kg/peers'
import { buildHierarchy, collapseDenseGraph } from '@/kg/layout'

const NODE_COLOR: Record<string, string> = {
  COURSE: '#5e6ad2',
  CHAPTER: '#f2c94c',
  CONCEPT: '#3498db',
  SUB_CONCEPT: '#27ae60',
}

const courses = ref<CourseView[]>([])
const courseId = ref<number | null>(null)
const chapterFilter = ref('')
const route = useRoute()

const nodes = ref<KgNodeView[]>([])
const relations = ref<KgRelationView[]>([])
const loading = ref(false)
const error = ref('')
const selectedName = ref<string | null>(null)
const viewMode = ref<'force' | 'tree'>('force')
const collapseEnabled = ref(true)

const chartRef = ref<HTMLDivElement | null>(null)

type ChartInstance = {
  setOption: (option: unknown, opts?: { notMerge?: boolean }) => void
  resize: () => void
  dispose: () => void
  on: (event: string, handler: (params: { data?: { id?: string | number } }) => void) => void
}

let chartInstance: ChartInstance | null = null
let echartsModule: Record<string, unknown> | null = null

/* -------------------------------- 派生数据 -------------------------------- */

const chapterOptions = computed(() => {
  const set = new Set<string>()
  for (const node of nodes.value) {
    if (node.chapter) set.add(node.chapter)
  }
  return [...set].sort((a, b) => a.localeCompare(b, 'zh-Hans-CN'))
})

const visibleNodes = computed(() => {
  const base = structuredGraph.value.nodes
  if (!chapterFilter.value) return base
  return base.filter((node) => node.chapter === chapterFilter.value)
})

const visibleNodeNames = computed(() => new Set(visibleNodes.value.map((n) => n.name)))

const visibleRelations = computed(() =>
  structuredGraph.value.relations.filter(
    (rel) =>
      visibleNodeNames.value.has(rel.source) && visibleNodeNames.value.has(rel.target),
  ),
)

/** 大图折叠：保留课程 / 章节骨架，选中节点时展开直接邻域（T6.14）。 */
const structuredGraph = computed(() =>
  collapseDenseGraph(nodes.value, relations.value, {
    enabled: viewMode.value === 'force' && collapseEnabled.value,
    focus: selectedName.value,
  }),
)

const hierarchyData = computed(() => buildHierarchy(visibleNodes.value, visibleRelations.value))

const degreeOf = computed(() => {
  const degree = new Map<string, number>()
  for (const rel of visibleRelations.value) {
    degree.set(rel.source, (degree.get(rel.source) ?? 0) + 1)
    degree.set(rel.target, (degree.get(rel.target) ?? 0) + 1)
  }
  return degree
})

const selectedNode = computed(() =>
  selectedName.value == null
    ? null
    : nodes.value.find((n) => n.name === selectedName.value) ?? null,
)

/** 选中节点的直接关联按学习语义分组（VZ-3 / VZ-4）。 */
const peerGroups = computed(() => groupPeers(nodes.value, relations.value, selectedName.value))

/** 来源文档标题：去掉扩展名后可直接用于文档库关键词筛选（T6.13 图谱→文档）。 */
const sourceDocTitle = computed(() => {
  const doc = selectedNode.value?.provenance?.doc
  return doc ? doc.replace(/\.(pdf|docx|txt)$/i, '') : ''
})

const totalNodes = computed(() => nodes.value.length)
const totalRelations = computed(() => relations.value.length)
const hiddenCount = computed(() => structuredGraph.value.hiddenCount)

/* -------------------------------- 数据加载 -------------------------------- */

async function loadCourses() {
  try {
    const resp = await fetchCourses()
    courses.value = resp.data
    const queryCourseId = Number(route.query.courseId)
    if (courseId.value == null && Number.isFinite(queryCourseId)
        && courses.value.some((course) => course.id === queryCourseId)) {
      courseId.value = queryCourseId
    }
    if (courseId.value == null && courses.value.length > 0) {
      courseId.value = courses.value[0].id
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : '课程列表加载失败'
  }
}

async function loadGraph() {
  if (courseId.value == null) return
  loading.value = true
  error.value = ''
  selectedName.value = null
  try {
    const [nodeResp, relResp] = await Promise.all([
      fetchKgNodes(courseId.value),
      fetchKgRelations(courseId.value),
    ])
    nodes.value = nodeResp.data.nodes ?? []
    relations.value = relResp.data.relations ?? []
    const topic = route.query.topic
    if (typeof topic === 'string' && nodes.value.some((node) => node.name === topic)) {
      selectedName.value = topic
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : '图谱数据加载失败，请稍后重试'
    nodes.value = []
    relations.value = []
  } finally {
    loading.value = false
    void renderChart()
  }
}

watch(courseId, () => {
  chapterFilter.value = ''
  void loadGraph()
})

watch(chapterFilter, () => void renderChart())
watch(viewMode, () => void renderChart())
watch(collapseEnabled, () => void renderChart())

/* -------------------------------- 图谱渲染 -------------------------------- */

function categoryIndex(type: string): number {
  const idx = NODE_CATEGORIES.indexOf(type)
  return idx === -1 ? 2 : idx
}

function lineStyle(type: string): 'solid' | 'dashed' | 'dotted' {
  if (type === 'SIBLING') return 'dashed'
  if (type === 'RELATED') return 'dotted'
  return 'solid'
}

type TreeNodeLike = { name: string; type: string; children?: TreeNodeLike[] }

function toEchartTree(node: TreeNodeLike): Record<string, unknown> {
  return {
    id: node.name,
    name: node.name,
    symbolSize: node.type === 'COURSE' ? 14 : node.type === 'CHAPTER' ? 10 : 7,
    itemStyle: { color: NODE_COLOR[node.type] ?? '#8a8a94' },
    children: node.children?.map(toEchartTree),
  }
}

const chartOption = computed(() => {
  if (viewMode.value === 'tree') {
    return {
      tooltip: { trigger: 'item' },
      series: [
        {
          type: 'tree',
          data: hierarchyData.value.map((node) => toEchartTree(node as unknown as TreeNodeLike)),
          layout: 'orthogonal',
          orient: 'LR',
          roam: true,
          initialTreeDepth: 3,
          symbolSize: 8,
          label: { position: 'left', fontSize: 10, distance: 6 },
          leaves: { label: { position: 'right', fontSize: 10 } },
          emphasis: { focus: 'descendant' },
          expandAndCollapse: true,
          animationDuration: 500,
        },
      ],
    }
  }

  const dense = visibleNodes.value.length > 40
  const data = visibleNodes.value.map((node) => {
    const degree = degreeOf.value.get(node.name) ?? 0
    const size = 12 + Math.min(18, degree * 1.5)
    const showLabel = !dense || node.type === 'CHAPTER' || node.type === 'COURSE' || degree >= 3
    return {
      id: node.name,
      name: node.name,
      category: categoryIndex(node.type),
      symbolSize: size,
      itemStyle: { color: NODE_COLOR[node.type] ?? '#8a8a94' },
      label: { show: showLabel, fontSize: 10 },
    }
  })
  const links = visibleRelations.value.map((rel) => ({
    source: rel.source,
    target: rel.target,
    value: RELATION_TEXT[rel.type] ?? rel.type,
    lineStyle: { type: lineStyle(rel.type), width: 1.2, curveness: 0.08 },
    label: {
      show: visibleNodes.value.length <= 40,
      fontSize: 9,
      formatter: RELATION_TEXT[rel.type] ?? rel.type,
    },
  }))
  return {
    tooltip: { trigger: 'item' },
    legend: {
      show: true,
      bottom: 0,
      textStyle: { fontSize: 11 },
      data: NODE_CATEGORIES.map((t) => NODE_TYPE_TEXT[t] ?? t),
    },
    series: [
      {
        type: 'graph',
        layout: 'force',
        roam: true,
        draggable: true,
        data,
        links,
        categories: NODE_CATEGORIES.map((t) => ({ name: NODE_TYPE_TEXT[t] ?? t })),
        force: { repulsion: 240, edgeLength: 90, gravity: 0.08 },
        edgeSymbol: ['none', 'arrow'],
        edgeSymbolSize: 7,
        emphasis: { focus: 'adjacency', lineStyle: { width: 2.2 } },
      },
    ],
  }
})

async function renderChart() {
  if (!chartRef.value) return
  await nextTick()
  if (!chartRef.value || chartRef.value.clientWidth < 80) return
  try {
    if (!echartsModule) {
      const echarts = await import('echarts/core')
      const { GraphChart, TreeChart } = await import('echarts/charts')
      const { TooltipComponent, LegendComponent } = await import('echarts/components')
      const { CanvasRenderer } = await import('echarts/renderers')
      echarts.use([GraphChart, TreeChart, TooltipComponent, LegendComponent, CanvasRenderer])
      echartsModule = echarts as unknown as Record<string, unknown>
    }
    const init = (echartsModule.init as (el: HTMLElement) => ChartInstance).bind(echartsModule)
    if (!chartInstance) {
      chartInstance = init(chartRef.value)
      chartInstance.on('click', (params) => {
        const id = params?.data?.id
        if (id != null) selectedName.value = String(id)
      })
    }
    chartInstance.setOption(chartOption.value, { notMerge: true })
    chartInstance.resize()
    requestAnimationFrame(() => chartInstance?.resize())
  } catch {
    // 渲染失败不阻断详情浏览；错误信息已由数据加载层兜底。
  }
}

function resizeChart() {
  chartInstance?.resize()
}

function selectNode(name: string) {
  selectedName.value = name
}

function clearSelection() {
  selectedName.value = null
}

onMounted(() => {
  void loadCourses().then(() => loadGraph())
  window.addEventListener('resize', resizeChart)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resizeChart)
  chartInstance?.dispose()
  chartInstance = null
})
</script>

<template>
  <section class="kg">
    <header class="kg-toolbar">
      <label class="scope-field">
        <span class="field-label">课程</span>
        <select v-model.number="courseId" class="scope-select">
          <option v-for="course in courses" :key="course.id" :value="course.id">
            {{ course.name }}（{{ course.code }}）
          </option>
        </select>
      </label>
      <label class="scope-field">
        <span class="field-label">章节过滤</span>
        <select v-model="chapterFilter" class="scope-select">
          <option :value="''">全部章节</option>
          <option v-for="chapter in chapterOptions" :key="chapter" :value="chapter">
            {{ chapter }}
          </option>
        </select>
      </label>
      <label class="scope-field">
        <span class="field-label">视图</span>
        <select v-model="viewMode" class="scope-select">
          <option value="force">力导向全图</option>
          <option value="tree">层次树</option>
        </select>
      </label>
      <label v-if="viewMode === 'force' && totalNodes > 40" class="collapse-toggle">
        <input v-model="collapseEnabled" type="checkbox" />
        大图精简
      </label>
      <div class="kg-stats">
        <span class="stat-chip">
          {{ totalNodes }} 节点 · {{ totalRelations }} 关系
          <template v-if="hiddenCount"> · 已折叠 {{ hiddenCount }} 节点</template>
        </span>
      </div>
      <button class="btn btn-ghost" type="button" :disabled="loading" @click="loadGraph">
        {{ loading ? '加载中…' : '重载图谱' }}
      </button>
    </header>

    <p v-if="error" class="form-error">{{ error }}</p>

    <div class="kg-grid">
      <section class="panel kg-canvas-panel">
        <div v-if="!loading && !visibleNodes.length" class="kg-empty">
          <b>{{ error ? '图谱数据未能加载' : courses.length === 0 ? '暂无可用课程' : '该课程还没有知识节点' }}</b>
          <p>知识点与关系入库后将在此展示。</p>
        </div>
        <div ref="chartRef" class="kg-canvas" v-show="visibleNodes.length"></div>
      </section>

      <aside class="panel kg-side">
        <template v-if="!selectedNode">
          <h2 class="panel-title">图例与说明</h2>
          <div class="legend">
            <div v-for="type in NODE_CATEGORIES" :key="type" class="legend-row">
              <span class="legend-dot" :style="{ background: NODE_COLOR[type] }"></span>
              <span>{{ NODE_TYPE_TEXT[type] ?? type }}</span>
            </div>
          </div>
          <div class="legend legend-rel">
            <div class="legend-row">
              <span class="legend-line solid"></span>
              <span>包含 / 前驱（有向）</span>
            </div>
            <div class="legend-row">
              <span class="legend-line dashed"></span>
              <span>并列（同级概念）</span>
            </div>
            <div class="legend-row">
              <span class="legend-line dotted"></span>
              <span>相关（横向弱关联）</span>
            </div>
          </div>
          <p class="kg-hint">点击图中节点查看定义、所属章节与前后驱关系；滚轮缩放，拖拽平移。</p>
        </template>

        <template v-else>
          <header class="detail-head">
            <h2 class="detail-name">{{ selectedNode.name }}</h2>
            <button class="btn btn-ghost mini-btn" type="button" @click="clearSelection">
              取消选中
            </button>
          </header>

          <div class="detail-chips">
            <span class="badge badge-up">{{ NODE_TYPE_TEXT[selectedNode.type] ?? selectedNode.type }}</span>
            <span class="badge badge-unknown">{{ KG_STATUS_TEXT[selectedNode.status] ?? selectedNode.status }}</span>
            <span v-if="selectedNode.chapter" class="badge badge-unknown">{{ selectedNode.chapter }}</span>
          </div>

          <p v-if="selectedNode.definition" class="detail-desc">{{ selectedNode.definition }}</p>
          <p v-else class="kg-hint">该知识点暂无定义描述。</p>

          <div v-if="selectedNode.aliases?.length" class="detail-aliases">
            <span class="field-label">别名</span>
            <div class="alias-tags">
              <span v-for="alias in selectedNode.aliases" :key="alias" class="alias-tag">{{ alias }}</span>
            </div>
          </div>

          <div v-if="selectedNode.provenance?.doc" class="rel-group source-doc">
            <h3>来源文档</h3>
            <router-link
              class="source-link"
              :to="{ name: 'documents', query: { keyword: sourceDocTitle } }"
            >
              {{ selectedNode.provenance.doc }}
            </router-link>
            <p v-if="selectedNode.provenance.section" class="kg-hint">
              来源片段：{{ selectedNode.provenance.section }}
            </p>
          </div>

          <div class="detail-groups">
            <div v-if="peerGroups.predecessors.length" class="rel-group">
              <h3>前驱 · 需先掌握（{{ peerGroups.predecessors.length }}）</h3>
              <ul>
                <li v-for="peer in peerGroups.predecessors" :key="`pre-${peer.name}`">
                  <button class="peer-btn" type="button" @click="selectNode(peer.name)">{{ peer.name }}</button>
                </li>
              </ul>
            </div>
            <div v-if="peerGroups.successors.length" class="rel-group">
              <h3>后继 · 学完再学（{{ peerGroups.successors.length }}）</h3>
              <ul>
                <li v-for="peer in peerGroups.successors" :key="`suc-${peer.name}`">
                  <button class="peer-btn" type="button" @click="selectNode(peer.name)">{{ peer.name }}</button>
                </li>
              </ul>
            </div>
            <div v-if="peerGroups.contains.length" class="rel-group">
              <h3>包含 / 组成（{{ peerGroups.contains.length }}）</h3>
              <ul>
                <li v-for="peer in peerGroups.contains" :key="`con-${peer.name}`">
                  <button class="peer-btn" type="button" @click="selectNode(peer.name)">{{ peer.name }}</button>
                </li>
              </ul>
            </div>
            <div v-if="peerGroups.sibling.length" class="rel-group">
              <h3>并列（{{ peerGroups.sibling.length }}）</h3>
              <ul>
                <li v-for="peer in peerGroups.sibling" :key="`sib-${peer.name}`">
                  <button class="peer-btn" type="button" @click="selectNode(peer.name)">{{ peer.name }}</button>
                </li>
              </ul>
            </div>
            <div v-if="peerGroups.related.length" class="rel-group">
              <h3>相关（{{ peerGroups.related.length }}）</h3>
              <ul>
                <li v-for="peer in peerGroups.related" :key="`rel-${peer.name}`">
                  <button class="peer-btn" type="button" @click="selectNode(peer.name)">{{ peer.name }}</button>
                </li>
              </ul>
            </div>
            <p
              v-if="
                !peerGroups.predecessors.length &&
                !peerGroups.successors.length &&
                !peerGroups.contains.length &&
                !peerGroups.sibling.length &&
                !peerGroups.related.length
              "
              class="kg-hint"
            >
              该节点暂无直接关联。
            </p>
          </div>

          <router-link class="btn btn-primary ask-link" :to="{ name: 'chat', query: { topic: selectedNode.name } }">
            向助教提问该知识点
          </router-link>
        </template>
      </aside>
    </div>
  </section>
</template>

<style scoped>
.kg {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-16);
}

.kg-toolbar {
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
  min-width: 200px;
}

.kg-stats {
  flex: 1;
}

.collapse-toggle {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--text-muted);
  height: 36px;
}

.stat-chip {
  font-size: 12px;
  color: var(--text-muted);
}

.kg-grid {
  display: grid;
  grid-template-columns: 1.6fr 1fr;
  gap: var(--spacing-16);
  align-items: start;
}

.kg-canvas-panel {
  min-height: 520px;
  position: relative;
}

.kg-canvas {
  width: 100%;
  height: 520px;
}

.kg-empty {
  padding: 64px 16px;
  text-align: center;
  color: var(--text-muted);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.kg-empty p {
  margin: 0;
  font-size: 13px;
  color: var(--text-faint);
}

.kg-side {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-12);
}

.legend {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.legend-rel {
  margin-top: var(--spacing-12);
}

.legend-row {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 12.5px;
  color: var(--text-ghost);
}

.legend-dot {
  display: inline-block;
  width: 10px;
  height: 10px;
  border-radius: 999px;
}

.legend-line {
  display: inline-block;
  width: 48px;
  height: 0;
  border-top-width: 1.6px;
  border-top-style: solid;
  border-color: var(--text-muted);
}

.legend-line.dashed {
  border-top-style: dashed;
}

.legend-line.dotted {
  border-top-style: dotted;
}

.kg-hint {
  margin: 0;
  font-size: 12px;
  line-height: 1.7;
  color: var(--text-faint);
}

.detail-head {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: var(--spacing-8);
}

.detail-name {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  word-break: break-all;
}

.mini-btn {
  height: 28px;
  padding: 0 10px;
  font-size: 12px;
  flex: none;
}

.detail-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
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

.detail-groups {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-12);
}

.source-link {
  display: inline-block;
  font-size: 12.5px;
  color: var(--color-indigo);
  word-break: break-all;
}

.rel-group h3 {
  margin: 0 0 6px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-muted);
}

.rel-group ul {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.peer-btn {
  border: 1px solid var(--color-border);
  border-radius: 999px;
  padding: 4px 11px;
  font-size: 12px;
  background: var(--color-panel);
  color: var(--text-ghost);
  cursor: pointer;
}

.peer-btn:hover {
  border-color: var(--color-indigo);
  color: var(--text-primary);
}

.ask-link {
  margin-top: auto;
  text-align: center;
  text-decoration: none;
  display: inline-block;
}

@media (max-width: 1100px) {
  .kg-grid {
    grid-template-columns: 1fr;
  }
}
</style>
