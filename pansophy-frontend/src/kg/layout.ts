import type { KgNodeView, KgRelationView } from '@/api/types'

/** 层次树节点：课程 → 章节 → 知识点。 */
export interface KgTreeNode {
  name: string
  type: string
  children?: KgTreeNode[]
}

const CHAPTER_TITLES: Record<string, string> = {
  '1': '第1章 概述',
  '2': '第2章 物理层',
  '3': '第3章 数据链路层',
  '4': '第4章 网络层',
  '5': '第5章 传输层',
  '6': '第6章 应用层',
  '7': '第7章 网络安全',
  '8': '第8章 互联网上的音频/视频服务',
  '9': '第9章 无线网络和移动网络',
}

/** 章节显示名：`4.2.2 IP地址（续）` → `第4章 网络层`；无编号时保留原名。 */
export function chapterGroupOf(chapter: string | null | undefined): string | null {
  const raw = (chapter ?? '').trim()
  if (!raw) return null
  const match = /^(\d+)(?:\.(\d+))?/.exec(raw)
  if (!match) return raw
  return CHAPTER_TITLES[match[1]] ?? `第${match[1]}章`
}

interface ChapterPath {
  chapter: string
  section: string
  subsection: string
}

/** 把教材章节串拆成“章 / 节 / 小节”，用于层次树三级骨架。 */
function chapterPathOf(chapterLabel: string): ChapterPath | null {
  const raw = chapterLabel.trim().replace(/[（(]\s*续\s*[）)]\s*$/, '').trim()
  const match = /^(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:\s+(.*))?$/.exec(raw)
  if (!match) return null
  const [major, minor, patch] = [match[1], match[2], match[3]]
  const title = (match[4] ?? '').replace(/\s+/g, '').trim()
  const chapter = CHAPTER_TITLES[major] ?? `第${major}章`
  if (!minor) {
    return { chapter, section: '', subsection: '' }
  }
  const section = `${major}.${minor} 节`
  if (!patch) {
    return { chapter, section, subsection: '' }
  }
  return {
    chapter,
    section,
    subsection: `${major}.${minor}.${patch}${title ? ` ${title}` : ''}`,
  }
}

export interface CollapseOptions {
  /** 超过该节点数视为大图，默认 40。 */
  threshold?: number
  /** 是否启用折叠；关闭时原样返回。 */
  enabled?: boolean
  /** 当前选中节点：其直接邻域随选中展开（局部展开）。 */
  focus?: string | null
}

export interface HierarchyOptions {
  /** 无 COURSE 节点时用于合成根节点的课程名。 */
  courseName?: string
}

export interface KgGraphSlice {
  nodes: KgNodeView[]
  relations: KgRelationView[]
  hiddenCount: number
}

/**
 * 大图折叠（T6.14）：节点数超过阈值时只保留课程 / 章节骨架，
 * 选中节点时额外展开其直接邻域，避免力导向图在密集图下不可读。
 */
export function collapseDenseGraph(
  nodes: KgNodeView[],
  relations: KgRelationView[],
  options: CollapseOptions = {},
): KgGraphSlice {
  const { threshold = 40, enabled = true, focus = null } = options
  if (!enabled || nodes.length <= threshold) {
    return { nodes, relations, hiddenCount: 0 }
  }

  const focusNames = new Set<string>()
  if (focus) {
    focusNames.add(focus)
    for (const rel of relations) {
      if (rel.source === focus) focusNames.add(rel.target)
      if (rel.target === focus) focusNames.add(rel.source)
    }
  }

  const skeleton = nodes.filter(
    (node) => node.type === 'COURSE' || node.type === 'CHAPTER',
  )
  if (skeleton.length === 0) {
    // 真实抽取图谱通常只有 CONCEPT，没有 COURSE / CHAPTER 骨架。
    // 此时按度数保留核心枢纽节点，避免折叠后画布为空。
    const degree = new Map<string, number>()
    for (const rel of relations) {
      degree.set(rel.source, (degree.get(rel.source) ?? 0) + 1)
      degree.set(rel.target, (degree.get(rel.target) ?? 0) + 1)
    }
    const ranked = [...nodes].sort(
      (a, b) => (degree.get(b.name) ?? 0) - (degree.get(a.name) ?? 0),
    )
    const keptNames = new Set(ranked.slice(0, Math.max(1, threshold)).map((node) => node.name))
    for (const name of focusNames) keptNames.add(name)
    const kept = nodes.filter((node) => keptNames.has(node.name))
    const names = new Set(kept.map((node) => node.name))
    const keptRelations = relations.filter(
      (rel) => names.has(rel.source) && names.has(rel.target),
    )
    return { nodes: kept, relations: keptRelations, hiddenCount: nodes.length - kept.length }
  }

  const kept = nodes.filter(
    (node) =>
      node.type === 'COURSE' ||
      node.type === 'CHAPTER' ||
      focusNames.has(node.name),
  )
  const names = new Set(kept.map((node) => node.name))
  const keptRelations = relations.filter(
    (rel) => names.has(rel.source) && names.has(rel.target),
  )
  return { nodes: kept, relations: keptRelations, hiddenCount: nodes.length - kept.length }
}

/**
 * 层次树视图（T6.14）：课程作根，章节按 CONTAINS 或章节名挂载，
 * 未显式连边的知识点回落到所属章节 / 课程，保证节点不丢。
 *
 * 真实抽取图谱通常没有 COURSE / CHAPTER 节点，只有 CONCEPT + `chapter` 字段；
 * 此时按章节合成一层树骨架，避免 ECharts 把多个根节点只渲染成第一个。
 */
export function buildHierarchy(
  nodes: KgNodeView[],
  relations: KgRelationView[],
  options: HierarchyOptions = {},
): KgTreeNode[] {
  const byName = new Map(nodes.map((node) => [node.name, node]))
  const parentOf = new Map<string, string>()

  for (const rel of relations) {
    if (rel.type !== 'CONTAINS') continue
    if (rel.source === rel.target) continue
    if (!byName.has(rel.source) || !byName.has(rel.target)) continue
    if (!parentOf.has(rel.target)) parentOf.set(rel.target, rel.source)
  }

  const courseNode = nodes.find((node) => node.type === 'COURSE') ?? null
  const chapterNames = new Set(
    nodes.filter((node) => node.type === 'CHAPTER').map((node) => node.name),
  )

  if (!courseNode && chapterNames.size === 0) {
    return buildChapterHierarchy(nodes, parentOf, options.courseName)
  }

  const courseName = courseNode?.name ?? null

  for (const node of nodes) {
    if (node.type === 'COURSE' || parentOf.has(node.name)) continue
    if (node.chapter && chapterNames.has(node.chapter) && node.chapter !== node.name) {
      parentOf.set(node.name, node.chapter)
    } else if (courseName && courseName !== node.name) {
      parentOf.set(node.name, courseName)
    }
  }

  const childrenOf = new Map<string, KgNodeView[]>()
  for (const node of nodes) {
    if (!parentOf.has(node.name)) continue
    const parent = parentOf.get(node.name)!
    const bucket = childrenOf.get(parent) ?? []
    bucket.push(node)
    childrenOf.set(parent, bucket)
  }

  const build = (node: KgNodeView, stack = new Set<string>()): KgTreeNode => {
    if (stack.has(node.name)) {
      return { name: node.name, type: node.type }
    }
    const nextStack = new Set(stack)
    nextStack.add(node.name)
    return {
      name: node.name,
      type: node.type,
      children: (childrenOf.get(node.name) ?? []).map((child) => build(child, nextStack)),
    }
  }

  const roots: KgTreeNode[] = []
  for (const node of nodes) {
    if (parentOf.has(node.name)) continue
    if (node.type === 'COURSE' || !courseName) {
      roots.push(build(node))
    }
  }
  return roots
}

/** 无真实课程 / 章节节点时，按 `chapter` 字段合成“课程 → 章 → 节 → 小节 → 知识点”。 */
function buildChapterHierarchy(
  nodes: KgNodeView[],
  parentOf: Map<string, string>,
  courseNameInput?: string,
): KgTreeNode[] {
  const childrenOf = new Map<string, KgNodeView[]>()
  for (const node of nodes) {
    if (!parentOf.has(node.name)) continue
    const parent = parentOf.get(node.name)!
    const bucket = childrenOf.get(parent) ?? []
    bucket.push(node)
    childrenOf.set(parent, bucket)
  }

  const root: KgTreeNode = {
    name: courseNameInput?.trim() || '课程知识图谱',
    type: 'COURSE',
    children: [],
  }
  const chapterGroups = new Map<string, KgTreeNode>()
  const chapterOrder = new Map<string, number>()
  const sectionGroups = new Map<string, KgTreeNode>()
  const subsectionGroups = new Map<string, KgTreeNode>()
  const unclassified: KgTreeNode = { name: '未归类知识点', type: 'CHAPTER', children: [] }
  const built = new Set<string>()

  function groupFor(chapter: string): KgTreeNode {
    const path = chapterPathOf(chapter)
    if (!path) {
      const flat = chapterGroups.get(chapter) ??
        { name: chapter, type: 'CHAPTER', children: [] }
      chapterGroups.set(chapter, flat)
      return flat
    }
    const chapterKey = path.chapter
    let chapterGroup = chapterGroups.get(chapterKey)
    if (!chapterGroup) {
      chapterGroup = { name: chapterKey, type: 'CHAPTER', children: [] }
      chapterGroups.set(chapterKey, chapterGroup)
      const order = /^第(\d+)/.exec(chapterKey)
      chapterOrder.set(chapterKey, order ? Number(order[1]) : 999)
    }
    if (!path.section) return chapterGroup

    const sectionKey = `${chapterKey}|${path.section}`
    let sectionGroup = sectionGroups.get(sectionKey)
    if (!sectionGroup) {
      sectionGroup = { name: path.section, type: 'CHAPTER', children: [] }
      sectionGroups.set(sectionKey, sectionGroup)
      chapterGroup.children?.push(sectionGroup)
    }
    if (!path.subsection) return sectionGroup

    const subsectionKey = `${sectionKey}|${path.subsection}`
    let subsectionGroup = subsectionGroups.get(subsectionKey)
    if (!subsectionGroup) {
      subsectionGroup = { name: path.subsection, type: 'CHAPTER', children: [] }
      subsectionGroups.set(subsectionKey, subsectionGroup)
      sectionGroup.children?.push(subsectionGroup)
    }
    return subsectionGroup
  }

  const build = (node: KgNodeView, stack = new Set<string>()): KgTreeNode | null => {
    if (built.has(node.name)) return null
    if (stack.has(node.name)) return null
    const nextStack = new Set(stack)
    nextStack.add(node.name)
    built.add(node.name)
    const children = (childrenOf.get(node.name) ?? [])
      .map((child) => build(child, nextStack))
      .filter((child): child is KgTreeNode => child !== null)
    return { name: node.name, type: node.type, children }
  }

  const attach = (node: KgNodeView) => {
    const tree = build(node)
    if (!tree) return
    const chapter = node.chapter?.trim()
    const group = chapter ? groupFor(chapter) : unclassified
    group.children?.push(tree)
  }

  // 先挂没有 CONTAINS 父节点的顶层节点，再兜底挂载环或断链中的节点。
  for (const node of nodes) {
    if (!parentOf.has(node.name)) attach(node)
  }
  for (const node of nodes) {
    if (!built.has(node.name)) attach(node)
  }

  const sortedChapters = [...chapterGroups.entries()]
    .sort(([a], [b]) => (chapterOrder.get(a) ?? 999) - (chapterOrder.get(b) ?? 999)
      || a.localeCompare(b, 'zh-Hans-CN'))
    .map(([, group]) => group)
  root.children = [
    ...sortedChapters,
    ...(unclassified.children?.length ? [unclassified] : []),
  ]
  return [root]
}
