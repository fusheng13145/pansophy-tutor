<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { fetchKgCatalog, fetchKgSubgraph } from '@/api/kg'
import { fetchCourses } from '@/api/course'
import type { CourseView, KgCatalog, KgNodeView, KgRelationView, KgSubgraph } from '@/api/types'
import {
  KG_STATUS_TEXT,
  NODE_CATEGORIES,
  NODE_TYPE_TEXT,
  RELATION_TEXT,
  RELATION_TYPES,
} from '@/kg/labels'
import { groupPeers } from '@/kg/peers'
import { catalogToTree } from '@/kg/layout'

const NODE_COLOR: Record<string, string> = {
  COURSE: '#5e6ad2',
  CHAPTER: '#f2c94c',
  SECTION: '#8b93a7',
  CONCEPT: '#3498db',
  SUB_CONCEPT: '#27ae60',
  AGGREGATE: '#b8bcc8',
}

const courses = ref<CourseView[]>([])
const courseId = ref<number | null>(null)
const chapterFilter = ref('')
const route = useRoute()

const nodes = ref<KgNodeView[]>([])
const relations = ref<KgRelationView[]>([])
const catalog = ref<KgCatalog | null>(null)
const subgraph = ref<KgSubgraph | null>(null)
const browsePage = ref(1)
const loading = ref(false)
const error = ref('')
const selectedName = ref<string | null>(null)
const viewMode = ref<'force' | 'tree' | 'chapter' | 'browse'>('force')

const currentCourse = computed(() => courses.value.find((course) => course.id === courseId.value) ?? null)

const chartRef = ref<HTMLDivElement | null>(null)

type ChartInstance = {
  setOption: (option: unknown, opts?: { notMerge?: boolean }) => void
  resize: () => void
  dispose: () => void
  on: (
    event: string,
    handler: (params: {
      data?: { id?: string | number }
      dataIndex?: number
    }) => void,
  ) => void
  getModel?: () => {
    getSeriesByIndex: (index: number) => {
      forceLayout?: { setFixed: (index: number) => void }
      getData: () => {
        indexOfName: (name: string) => number
        getName: (index: number) => string
        getItemLayout: (index: number) => number[] | undefined
      }
    }
  }
}

let chartInstance: ChartInstance | null = null
let echartsModule: Record<string, unknown> | null = null
let dragStart: { id: string; x: number; y: number } | null = null
let graphRequestToken = 0
const isFullscreen = ref(false)

function nodeLayout(id: string): number[] | null {
  const data = (chartInstance as ChartInstance | null)
    ?.getModel?.()
    ?.getSeriesByIndex(0)
    ?.getData()
  if (!data) return null
  const index = data.indexOfName(id)
  if (index < 0) return null
  return data.getItemLayout(index) ?? null
}

function eventNodeName(params: {
  data?: { id?: string | number }
  dataIndex?: number
}): string | null {
  if (params.data?.id != null) return String(params.data.id)
  if (params.dataIndex == null) return null
  const data = chartInstance?.getModel?.().getSeriesByIndex(0)?.getData()
  return data ? data.getName(params.dataIndex) : null
}

/* -------------------------------- 派生数据 -------------------------------- */

const chapterOptions = computed(() =>
  (catalog.value?.chapters ?? []).map((chapter) => ({
    code: chapter.code,
    name: chapter.name,
    count: chapter.knowledgeCount,
  })),
)

/** 章节图谱 / 分页浏览默认进入第一张“正文章”，避免一进来只看到 8 个前言节点。 */
function defaultChapterCode(): string {
  return chapterOptions.value.find((chapter) => chapter.code !== '0')?.code
    ?? chapterOptions.value[0]?.code
    ?? ''
}

const relationTypeFilter = ref<string[]>([])
const relationTypeCounts = computed(() => {
  const source = viewMode.value === 'tree'
    ? catalog.value?.relationTypeCounts
    : subgraph.value?.relationTypeCounts
  return RELATION_TYPES
    .map((type) => ({ type, count: source?.[type] ?? 0 }))
    .filter((item) => item.count > 0)
})

const filteredByType = computed(() => {
  if (relationTypeFilter.value.length === 0) return relations.value
  return relations.value.filter((rel) => relationTypeFilter.value.includes(rel.type))
})

/** 服务端子图节点自带全局 degree，标签分级直接用它，不再由前端重复统计。 */
const degreeOf = computed(() => {
  const degree = new Map<string, number>()
  for (const node of nodes.value) {
    degree.set(node.name, node.degree ?? 0)
  }
  return degree
})

const chartNodes = computed(() => nodes.value)
const chartRelations = computed(() => filteredByType.value)
const displayedCatalog = computed<KgCatalog | null>(() => {
  if (!catalog.value) return null
  if (!chapterFilter.value) return catalog.value
  return {
    ...catalog.value,
    chapters: catalog.value.chapters.filter((chapter) => chapter.code === chapterFilter.value),
  }
})
const hierarchyData = computed(() =>
  displayedCatalog.value
    ? catalogToTree(displayedCatalog.value, currentCourse.value?.name ?? '课程知识图谱')
    : [],
)
const hasViewData = computed(() =>
  viewMode.value === 'tree'
    ? (displayedCatalog.value?.chapters.length ?? 0) > 0
    : chartNodes.value.length > 0,
)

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

const totalNodes = computed(() => catalog.value?.totalNodes ?? subgraph.value?.totalNodes ?? 0)
const scopedNodesCount = computed(() => {
  if (viewMode.value === 'tree') {
    if (!chapterFilter.value) return catalog.value?.totalNodes ?? 0
    return chapterOptions.value.find((chapter) => chapter.code === chapterFilter.value)?.count ?? 0
  }
  return subgraph.value?.scopeNodes ?? nodes.value.length
})
const displayedNodeCount = computed(() => nodes.value.length)
const hiddenCount = computed(() => Math.max(0, scopedNodesCount.value - displayedNodeCount.value))
const hasMore = computed(() => subgraph.value?.hasMore ?? false)
const browsePageCount = computed(() => subgraph.value?.pageCount ?? 1)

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

async function loadSubgraph(page = browsePage.value) {
  if (courseId.value == null) return
  const mode = viewMode.value === 'force'
    ? 'overview'
    : viewMode.value === 'chapter'
      ? 'chapter'
      : 'browse'
  if (mode !== 'overview' && !chapterFilter.value) {
    chapterFilter.value = defaultChapterCode()
    if (!chapterFilter.value) return
  }
  const token = ++graphRequestToken
  const pageSize = mode === 'chapter' ? 70 : mode === 'browse' ? 80 : 120
  const resp = await fetchKgSubgraph(courseId.value, {
    mode,
    chapter: chapterFilter.value || undefined,
    page: mode === 'browse' ? page : 1,
    pageSize,
    anchor: mode === 'chapter' ? selectedName.value ?? undefined : undefined,
  })
  if (token !== graphRequestToken) return
  subgraph.value = resp.data
  nodes.value = resp.data.nodes ?? []
  relations.value = resp.data.relations ?? []
  browsePage.value = resp.data.page ?? 1
  await nextTick()
  void renderChart()
}

async function loadGraph() {
  if (courseId.value == null) return
  loading.value = true
  error.value = ''
  selectedName.value = null
  nodes.value = []
  relations.value = []
  subgraph.value = null
  try {
    catalog.value = (await fetchKgCatalog(courseId.value, { maxSamples: 4 })).data
    if (viewMode.value !== 'tree') {
      await loadSubgraph(1)
    }
    const topic = route.query.topic
    if (typeof topic === 'string' && nodes.value.some((node) => node.name === topic)) {
      selectedName.value = topic
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : '图谱数据加载失败，请稍后重试'
    nodes.value = []
    relations.value = []
    subgraph.value = null
  } finally {
    loading.value = false
    void renderChart()
  }
}

watch(courseId, () => {
  chapterFilter.value = ''
  catalog.value = null
  void loadGraph()
})

watch(chapterFilter, () => {
  browsePage.value = 1
  if (viewMode.value === 'tree') {
    void renderChart()
  } else {
    void loadSubgraph(1)
  }
})
watch(viewMode, (mode) => {
  browsePage.value = 1
  if (mode === 'chapter' && !chapterFilter.value) {
    chapterFilter.value = defaultChapterCode()
  }
  if (mode === 'tree' || !catalog.value) {
    void renderChart()
    return
  }
  void loadSubgraph(1)
})
watch(browsePage, () => {
  if (viewMode.value === 'browse') void loadSubgraph(browsePage.value)
})
watch(selectedName, () => {
  // 章节图谱是“服务端中心 + 关联邻域”，点其他节点即换锚点重新请求。
  if (viewMode.value === 'chapter') void loadSubgraph(1)
})

/* -------------------------------- 图谱渲染 -------------------------------- */

function categoryIndex(type: string): number {
  const idx = NODE_CATEGORIES.indexOf(type)
  return idx === -1 ? 2 : idx
}

function lineStyle(type: string): 'solid' | 'dashed' | 'dotted' {
  if (type === 'INCLUDES' || type === 'IS_A' || type === 'SIBLING') return 'dashed'
  if (type === 'BELONGS_TO' || type === 'USED_FOR' || type === 'RELATED') return 'dotted'
  return 'solid'
}

type TreeNodeLike = {
  name: string
  type: string
  code?: string
  children?: TreeNodeLike[]
  knowledgeCount?: number
  sectionKey?: string
  aggregate?: boolean
}

function toEchartTree(node: TreeNodeLike): Record<string, unknown> {
  const isConcept = node.type === 'CONCEPT' || node.type === 'SUB_CONCEPT'
  const id = isConcept
    ? node.name
    : node.aggregate
      ? `__aggregate__${node.name}`
      : `__${node.type}__${node.sectionKey ?? node.name}`
  return {
    id,
    name: node.name,
    type: node.type,
    code: node.code,
    knowledgeCount: node.knowledgeCount,
    sectionKey: node.sectionKey,
    aggregate: node.aggregate,
    symbolSize: node.type === 'COURSE' ? 16 : node.type === 'CHAPTER' ? 12 : 7,
    itemStyle: { color: NODE_COLOR[node.type] ?? '#8a8a94' },
    label: node.type === 'COURSE'
      ? {
          position: 'top',
          rotate: 0,
          fontSize: 13,
          fontWeight: 'bold',
          backgroundColor: '#fff',
          padding: [3, 6],
          borderRadius: 4,
        }
      : undefined,
    children: node.children?.map(toEchartTree),
  }
}

const chartOption = computed(() => {
  if (viewMode.value === 'tree') {
    const roots = hierarchyData.value.map((node) => toEchartTree(node as unknown as TreeNodeLike))
    // 进入单章目录时把章作为树根，避免课程根与章节点在径向布局里挤在同一条轴线上。
    const singleChapter = chapterFilter.value
      ? (roots[0]?.children as Record<string, unknown>[] | undefined)
      : undefined
    const treeData = singleChapter?.length === 1
      ? singleChapter
      : roots.length <= 1
        ? roots
        : [{
            id: '__course_root__',
            name: currentCourse.value?.name ?? '课程知识图谱',
            symbolSize: 16,
            itemStyle: { color: NODE_COLOR.COURSE },
            label: { position: 'top', fontSize: 13, fontWeight: 'bold' },
            children: roots,
          }]
    return {
      tooltip: {
        trigger: 'item',
        formatter: (params: { name?: string; data?: TreeNodeLike }) => {
          const count = params.data?.knowledgeCount
          return count ? `${params.name}<br/>共 ${count} 个知识点` : String(params.name ?? '')
        },
      },
      series: [
        {
          type: 'tree',
          data: treeData,
          // 目录树用径向布局：课程居中、章外环、节按需展开。
          // 旧实现的 LR 正交树把 2,726 个叶子压在同一列，标签必然重叠。
          layout: 'radial',
          radius: '75%',
          roam: true,
          // 课程全图只展示到章；单章目录只展示到节，再点节展开代表知识点。
          initialTreeDepth: 1,
          expandAndCollapse: true,
          symbol: 'circle',
          lineStyle: { width: 1.3, curveness: 0.08, color: '#A5ABB6', opacity: 0.8 },
          label: {
            position: 'right',
            align: 'left',
            rotate: 0,
            fontSize: 10,
            distance: 6,
            overflow: 'truncate',
            width: 120,
            formatter: (params: { name?: string; data?: TreeNodeLike }) => {
              const name = String(params.name ?? '')
              if (params.data?.type === 'SECTION') {
                const code = name.match(/\d+(?:\.\d+)+/)?.[0]
                return code ?? name.slice(0, 6)
              }
              if (params.data?.type === 'CONCEPT' || params.data?.type === 'SUB_CONCEPT') {
                return name.length > 9 ? `${name.slice(0, 9)}…` : name
              }
              const count = params.data?.knowledgeCount
              return count ? `${name}（${count}）` : name
            },
          },
          labelLayout: { hideOverlap: true },
          levels: [
            { symbolSize: 16, label: { fontSize: 13, fontWeight: 'bold' } },
            { symbolSize: 12, label: { fontSize: 12, fontWeight: '600' } },
            { symbolSize: 8, label: { fontSize: 10 } },
            { symbolSize: 6, label: { show: false } },
            { symbolSize: 5, label: { show: false } },
          ],
          emphasis: { focus: 'descendant', lineStyle: { width: 2.2, opacity: 1 } },
          animationDuration: 300,
          animationDurationUpdate: 250,
          animationEasing: 'cubicOut',
        },
      ],
    }
  }

  const displayed = chartNodes.value
  const dense = displayed.length > 40
  const degrees = displayed.map((node) => degreeOf.value.get(node.name) ?? 0).sort((a, b) => b - a)
  // 只给度数最高的约 20 个枢纽节点显示常驻标签，其余节点靠 hover / 点击查看，
  // 避免 100+ 个标签叠成一团（旧图“看不清”的主要原因之一）。
  const labelCutoff = Math.max(8, degrees[Math.min(19, degrees.length - 1)] ?? 0)
  const data = displayed.map((node) => {
    const degree = degreeOf.value.get(node.name) ?? 0
    const size = 7 + Math.min(15, degree * 1.2)
    const showLabel = !dense || degree >= labelCutoff || node.type === 'COURSE' || node.type === 'CHAPTER'
    return {
      id: node.name,
      name: node.name,
      category: categoryIndex(node.type),
      symbolSize: size,
      draggable: true,
      cursor: 'grab',
      itemStyle: { color: NODE_COLOR[node.type] ?? '#8a8a94' },
      label: { show: showLabel, fontSize: 10, silent: true },
    }
  })
  const links = chartRelations.value.map((rel) => ({
    source: rel.source,
    target: rel.target,
    value: RELATION_TEXT[rel.type] ?? rel.type,
    lineStyle: { type: lineStyle(rel.type), width: 1.1, curveness: 0.08, opacity: 0.65 },
    label: {
      show: displayed.length <= 30,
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
        zoom: 0.82,
        data,
        links,
        categories: NODE_CATEGORIES.map((t) => ({ name: NODE_TYPE_TEXT[t] ?? t })),
        // 用环形初始化代替随机散点，再做一次静态力导向收敛；关闭持续动画，
        // 避免每帧重排 2,000+ 节点的布局与标签层。
        force: {
          initLayout: 'circular',
          repulsion: 180,
          edgeLength: 70,
          gravity: 0.06,
          friction: 0.9,
          layoutAnimation: false,
        },
        edgeSymbol: ['none', 'arrow'],
        edgeSymbolSize: 6,
        labelLayout: { hideOverlap: true },
        emphasis: {
          focus: 'adjacency',
          label: { show: true, silent: true },
          lineStyle: { width: 2.2 },
        },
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
        const treeNode = params?.data as { type?: string; name?: string; code?: string } | undefined
        if (viewMode.value === 'tree' && treeNode?.type) {
          if (treeNode.type === 'COURSE') {
            chapterFilter.value = ''
          } else if (treeNode.type === 'CHAPTER') {
            chapterFilter.value = String(treeNode.code ?? '')
          }
          return
        }
        const id = params?.data?.id
        if (id == null) return
        const name = String(id)
        // 树上的章 / 节 / 聚合节点是合成节点，不能当作知识点详情选中。
        if (nodes.value.some((node) => node.name === name)) {
          selectedName.value = name
        }
      })
      chartInstance.on('mousedown', (params) => {
        const id = eventNodeName(params)
        if (id == null) return
        const point = nodeLayout(id)
        dragStart = {
          id,
          x: point?.[0] ?? 0,
          y: point?.[1] ?? 0,
        }
      })
      chartInstance.on('mouseup', (params) => {
        const start = dragStart
        dragStart = null
        if (!start) return
        const id = eventNodeName(params)
        if (id != null && id !== start.id) return
        const point = nodeLayout(start.id)
        if (!point) return
        const moved = Math.abs(point[0] - start.x) + Math.abs(point[1] - start.y)
        if (moved < 3) return
        // ECharts 拖拽结束会 setUnfixed 并重新跑力导向；延迟一拍再固定，
        // 让节点停在用户放下的位置，而不是被斥力拉回。
        setTimeout(() => {
          const series = chartInstance?.getModel?.().getSeriesByIndex(0)
          const data = series?.getData()
          if (!data) return
          const index = data.indexOfName(start.id)
          if (index >= 0) series?.forceLayout?.setFixed(index)
        }, 0)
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

function resetView() {
  void renderChart()
}

async function toggleFullscreen() {
  const target = chartRef.value?.parentElement
  if (!target) return
  if (document.fullscreenElement) {
    await document.exitFullscreen()
  } else {
    await target.requestFullscreen()
  }
}

function onFullscreenChange() {
  isFullscreen.value = Boolean(document.fullscreenElement)
  chartInstance?.resize()
}

function selectNode(name: string) {
  selectedName.value = name
}

function clearSelection() {
  selectedName.value = null
}

function toggleRelationType(type: string) {
  const index = relationTypeFilter.value.indexOf(type)
  if (index >= 0) {
    relationTypeFilter.value.splice(index, 1)
  } else {
    relationTypeFilter.value.push(type)
  }
}

function clearRelationFilter() {
  relationTypeFilter.value = []
}

onMounted(() => {
  void loadCourses().then(() => loadGraph())
  window.addEventListener('resize', resizeChart)
  document.addEventListener('fullscreenchange', onFullscreenChange)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resizeChart)
  document.removeEventListener('fullscreenchange', onFullscreenChange)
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
          <option v-for="chapter in chapterOptions" :key="chapter.code" :value="chapter.code">
            {{ chapter.name }}（{{ chapter.count }}）
          </option>
        </select>
      </label>
      <label class="scope-field">
        <span class="field-label">视图</span>
        <select v-model="viewMode" class="scope-select">
          <option value="force">力导向全图</option>
          <option value="chapter">章节图谱</option>
          <option value="tree">层次树</option>
          <option value="browse">分页浏览</option>
        </select>
      </label>
      <div class="kg-stats">
        <span class="stat-chip">
          <template v-if="viewMode === 'tree'">
            目录树覆盖 {{ scopedNodesCount }} 个知识点 · 每节 4 个代表
          </template>
          <template v-else-if="viewMode === 'browse'">
            第 {{ browsePage }} / {{ browsePageCount }} 页 · 本页 {{ displayedNodeCount }} / {{ scopedNodesCount }} 节点 · 当前连线 {{ chartRelations.length }}
          </template>
          <template v-else>
            服务端子图 {{ displayedNodeCount }} / {{ scopedNodesCount }} 节点 · 当前连线 {{ chartRelations.length }}
            · 全课程 {{ totalNodes }} 节点
          </template>
          <template v-if="viewMode !== 'tree' && viewMode !== 'browse' && hiddenCount"> · 余下 {{ hiddenCount }} 节点未渲染</template>
          <template v-if="viewMode === 'tree'"> · 点击章进入该章，选“全部章节”返回</template>
          <template v-if="viewMode === 'chapter'"> · 中心概念 + 关联邻域</template>
        </span>
      </div>
      <div v-if="viewMode === 'browse'" class="kg-pager">
        <button class="btn btn-ghost" type="button" :disabled="browsePage <= 1 || loading" @click="browsePage -= 1">
          上一页
        </button>
        <span class="pager-page">{{ browsePage }} / {{ browsePageCount }}</span>
        <button class="btn btn-ghost" type="button" :disabled="!hasMore || loading" @click="browsePage += 1">
          下一页
        </button>
      </div>
      <div v-if="relationTypeCounts.length" class="kg-relation-filters">
        <button
          v-if="relationTypeFilter.length"
          class="relation-chip active"
          type="button"
          @click="clearRelationFilter"
        >
          全部
        </button>
        <button
          v-for="item in relationTypeCounts"
          :key="item.type"
          class="relation-chip"
          :class="{ active: relationTypeFilter.includes(item.type) }"
          type="button"
          @click="toggleRelationType(item.type)"
        >
          {{ RELATION_TEXT[item.type] ?? item.type }} {{ item.count }}
        </button>
      </div>
      <button class="btn btn-ghost" type="button" :disabled="loading" @click="loadGraph">
        {{ loading ? '加载中…' : '重载图谱' }}
      </button>
      <button class="btn btn-ghost" type="button" @click="resetView">重置视图</button>
      <button class="btn btn-ghost" type="button" @click="toggleFullscreen">
        {{ isFullscreen ? '退出全屏' : '全屏' }}
      </button>
    </header>

    <p v-if="error" class="form-error">{{ error }}</p>

    <div class="kg-grid">
      <section class="panel kg-canvas-panel">
        <div v-if="!loading && !hasViewData" class="kg-empty">
          <b>{{ error ? '图谱数据未能加载' : courses.length === 0 ? '暂无可用课程' : '该课程还没有知识节点' }}</b>
          <p>知识点与关系入库后将在此展示。</p>
        </div>
        <div ref="chartRef" class="kg-canvas" v-show="hasViewData"></div>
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
              <span>包含 / 包括 / 属于 / 是 / 用于 / 前驱（有向）</span>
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
          <p class="kg-hint">
            层次树点击“章”进入该章目录（章节过滤选“全部章节”返回全课程），点击“节”展开代表知识点；
            全图按节抽样、章节图谱以核心概念 + 关联邻域展示，点击其他节点即可切换中心。
            滚轮缩放，拖拽平移。
          </p>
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
  flex: 1 1 100%;
  order: 10;
}

.kg-pager {
  display: flex;
  align-items: center;
  gap: 8px;
}

.pager-page {
  font-size: 12px;
  color: var(--text-muted);
  min-width: 52px;
  text-align: center;
}

.stat-chip {
  font-size: 12px;
  color: var(--text-muted);
}

.kg-relation-filters {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.relation-chip {
  border: 1px solid var(--border-subtle);
  background: transparent;
  color: var(--text-muted);
  border-radius: 999px;
  padding: 4px 10px;
  font-size: 12px;
  cursor: pointer;
}

.relation-chip.active {
  border-color: var(--accent);
  color: var(--accent);
  background: color-mix(in srgb, var(--accent) 12%, transparent);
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
