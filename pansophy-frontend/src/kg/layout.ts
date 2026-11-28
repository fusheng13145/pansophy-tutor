import type { KgNodeView, KgRelationView } from '@/api/types'

/** 层次树节点：课程 → 章 → 节（知识点标签）→ 代表知识点。 */
export interface KgTreeNode {
  name: string
  type: string
  children?: KgTreeNode[]
  /** 该节真实知识点总数，用于树上显示“N 个知识点”。 */
  knowledgeCount?: number
  /** 节节点；没有它时为章或课程节点。 */
  sectionKey?: string
  /** 超量知识点聚合节点，不参与点击选中。 */
  aggregate?: boolean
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

const APPENDIX_TITLES: Record<string, string> = {
  A: '附录A 部分习题的解答',
  B: '附录B 英文缩写词',
  C: '附录C 参考文献与网址',
}

/** 清理教材 PDF 抽取产生的多余空格，保留技术缩写（如 TCP/IP）。 */
export function normalizeDisplayLabel(raw: string): string {
  return raw
    .replace(/\u3000/g, ' ')
    .replace(/\s+/g, ' ')
    .replace(/\s*\/\s*/g, '/')
    .replace(/([\u4e00-\u9fff])\s+([\u4e00-\u9fff])/g, '$1$2')
    .replace(/[（(]\s*续\s*[）)]\s*$/, '')
    .trim()
}

/** 章节显示名：`4.2.2 IP地址（续）` → `第4章 网络层`；没有编号时保留原名。 */
export function chapterGroupOf(chapter: string | null | undefined): string | null {
  const raw = normalizeDisplayLabel((chapter ?? '').trim())
  if (!raw) return null

  const chapterMatch = /^第\s*(\d+)\s*章/.exec(raw)
  if (chapterMatch) {
    return CHAPTER_TITLES[chapterMatch[1]] ?? `第${chapterMatch[1]}章`
  }

  // 分章文件名：计算机网络_第4章.txt。
  const fileChapterMatch = /_第\s*(\d+)\s*章/.exec(raw)
  if (fileChapterMatch) {
    return CHAPTER_TITLES[fileChapterMatch[1]] ?? `第${fileChapterMatch[1]}章`
  }

  const appendixMatch = /^附\s*录\s*([ABC])/i.exec(raw)
  if (appendixMatch) {
    return APPENDIX_TITLES[appendixMatch[1].toUpperCase()] ?? `附录${appendixMatch[1].toUpperCase()}`
  }
  const fileAppendixMatch = /_附\s*录\s*([ABC])/i.exec(raw)
  if (fileAppendixMatch) {
    return APPENDIX_TITLES[fileAppendixMatch[1].toUpperCase()] ?? `附录${fileAppendixMatch[1].toUpperCase()}`
  }
  if (raw.includes('_前言')) return '前言'

  const numericMatch = /^(\d+)(?:\.|$)/.exec(raw)
  if (numericMatch) {
    return CHAPTER_TITLES[numericMatch[1]] ?? `第${numericMatch[1]}章`
  }

  if (raw === '前言') return '前言'
  return raw
}

/** 章节排序键：前言 → 第1~9章 → 附录A/B/C → 其他。 */
function chapterOrderOf(chapter: string): number {
  if (chapter === '前言') return 0
  const chapterMatch = /^第(\d+)章/.exec(chapter)
  if (chapterMatch) return Number(chapterMatch[1])
  const appendixMatch = /^附录([ABC])/.exec(chapter)
  if (appendixMatch) return 100 + appendixMatch[1].charCodeAt(0) - 64
  return 999
}

/** 节排序键：按 1.2.3 的数字段排序，非编号标签排在后面。 */
function sectionOrderOf(section: string): [number, number, number, string] {
  const match = /^(\d+)(?:\.(\d+))?(?:\.(\d+))?/.exec(section)
  if (!match) return [999, 999, 999, section]
  return [
    Number(match[1]),
    match[2] == null ? 0 : Number(match[2]),
    match[3] == null ? 0 : Number(match[3]),
    section,
  ]
}

/** 树上的节标题：去掉“本章知识点”等合成标签，保留真实小节名。 */
function sectionLabelOf(chapter: string | null | undefined, doc: string | null | undefined): string {
  const raw = normalizeDisplayLabel((chapter ?? '').trim())
  if (raw) {
    if (/^第\s*\d+\s*章/.test(raw) || /^附\s*录/.test(raw)) return '本章知识点'
    if (raw === '前言') return '前言'
    return raw
  }
  const group = chapterGroupOf(doc)
  if (group === '前言') return '前言'
  if (group?.startsWith('附录')) return '附录知识点'
  return '本章知识点'
}

/** 从节点的 chapter / 来源文档推导所属章，避免“未归类”成为最大分支。 */
function nodeChapterOf(node: KgNodeView): string {
  return chapterGroupOf(node.chapter)
    ?? chapterGroupOf(node.provenance?.section)
    ?? chapterGroupOf(node.provenance?.doc)
    ?? '未归类知识点'
}

/** 构建“课程 → 章 → 节 → 代表知识点”的目录树。 */
function buildOutlineHierarchy(
  nodes: KgNodeView[],
  relations: KgRelationView[],
  courseName: string,
  maxConceptsPerSection: number,
): KgTreeNode[] {
  const degree = new Map<string, number>()
  for (const rel of relations) {
    degree.set(rel.source, (degree.get(rel.source) ?? 0) + 1)
    degree.set(rel.target, (degree.get(rel.target) ?? 0) + 1)
  }

  const root: KgTreeNode = {
    name: courseName,
    type: 'COURSE',
    children: [],
  }
  const chapterNodes = new Map<string, KgTreeNode>()
  const sectionNodes = new Map<string, KgTreeNode>()
  const sectionBuckets = new Map<string, KgNodeView[]>()

  for (const node of nodes) {
    if (node.type === 'COURSE' || node.type === 'CHAPTER') continue
    const chapter = nodeChapterOf(node)
    const section = sectionLabelOf(node.chapter ?? node.provenance?.section, node.provenance?.doc)
    const chapterNode = chapterNodes.get(chapter) ?? { name: chapter, type: 'CHAPTER', children: [] }
    chapterNodes.set(chapter, chapterNode)
    const sectionKey = `${chapter}|${section}`
    const sectionNode = sectionNodes.get(sectionKey) ?? {
      name: section,
      type: 'SECTION',
      sectionKey,
      children: [],
    }
    sectionNodes.set(sectionKey, sectionNode)
    const bucket = sectionBuckets.get(sectionKey) ?? []
    bucket.push(node)
    sectionBuckets.set(sectionKey, bucket)
  }

  for (const [sectionKey, sectionNode] of sectionNodes) {
    const bucket = sectionBuckets.get(sectionKey) ?? []
    const sorted = [...bucket].sort(
      (a, b) => (degree.get(b.name) ?? 0) - (degree.get(a.name) ?? 0)
        || a.name.localeCompare(b.name, 'zh-Hans-CN'),
    )
    const shown = sorted.slice(0, maxConceptsPerSection)
    sectionNode.knowledgeCount = bucket.length
    sectionNode.children = shown.map((node) => ({
      name: node.name,
      type: node.type,
      children: [],
    }))
    if (sorted.length > shown.length) {
      sectionNode.children?.push({
        name: `其余 ${sorted.length - shown.length} 个知识点`,
        type: 'AGGREGATE',
        aggregate: true,
      })
    }
  }

  const chapters = [...chapterNodes.values()].sort(
    (a, b) => chapterOrderOf(a.name) - chapterOrderOf(b.name)
      || a.name.localeCompare(b.name, 'zh-Hans-CN'),
  )
  for (const chapterNode of chapterNodes.values()) {
    chapterNode.children = [...sectionNodes.values()]
      .filter((section) => section.sectionKey?.startsWith(`${chapterNode.name}|`))
      .sort((a, b) => {
        const left = sectionOrderOf(a.name)
        const right = sectionOrderOf(b.name)
        return left[0] - right[0] || left[1] - right[1] || left[2] - right[2]
          || left[3].localeCompare(right[3], 'zh-Hans-CN', { numeric: true })
      })
    chapterNode.knowledgeCount = chapterNode.children.reduce(
      (sum, section) => sum + (section.knowledgeCount ?? 0),
      0,
    )
  }
  root.children = chapters
  return [root]
}

/**
 * 实际图谱的层次树：不按 CONTAINS 边任意串接，而是按教材章节元数据
 * 生成目录骨架；每节只列代表知识点，其余折叠为计数节点，避免 2,726 个叶子
 * 在 radial/orthogonal 布局里互相压盖。
 */
export function buildCatalogTree(
  nodes: KgNodeView[],
  relations: KgRelationView[],
  options: { courseName?: string; maxConceptsPerSection?: number } = {},
): KgTreeNode[] {
  return buildOutlineHierarchy(
    nodes,
    relations,
    options.courseName?.trim() || '课程知识图谱',
    Math.max(1, options.maxConceptsPerSection ?? 4),
  )
}

export interface KgGraphSlice {
  nodes: KgNodeView[]
  relations: KgRelationView[]
  hiddenCount: number
}

export interface SampleOptions {
  /** 单次渲染最多节点数，默认 160；2,726 节点全量力导向会直接卡死。 */
  maxNodes?: number
  /** 选中节点及其直接邻域必须保留。 */
  focus?: string | null
  /**
   * section：按节抽样，适合全局总览（边少、章节覆盖均匀）；
   * hub：按度数取枢纽，适合单章局部（保证章内有中心结构）。
   */
  strategy?: 'section' | 'hub'
}

/**
 * 力导向图抽样：先按“节”选代表，而不是按章选前 N 个高度数节点。
 *
 * 原因：同一章内高度数节点彼此连接最密，按章取 top-N 会在 100 个节点里
 * 产生 600+ 条边，形成毛线团；按节各取 1 个代表时，120 个节点通常只有
 * 100 条边，既保留章节覆盖，又显著降低视觉密度和力导向迭代成本。
 *
 * 不生成任何假节点、不造边；只做展示抽样，关系和溯源仍来自真实数据。
 */
export function sampleDenseGraph(
  nodes: KgNodeView[],
  relations: KgRelationView[],
  options: SampleOptions = {},
): KgGraphSlice {
  const maxNodes = Math.max(1, options.maxNodes ?? 160)
  if (nodes.length <= maxNodes) {
    return { nodes, relations, hiddenCount: 0 }
  }

  const degree = new Map<string, number>()
  for (const rel of relations) {
    degree.set(rel.source, (degree.get(rel.source) ?? 0) + 1)
    degree.set(rel.target, (degree.get(rel.target) ?? 0) + 1)
  }

  if (options.strategy === 'hub') {
    const focus = options.focus
    let selected: Set<string>
    if (focus && nodes.some((node) => node.name === focus)) {
      // 章节局部图默认展示“中心概念 + 关联邻域”，先取一跳，再按度数补二跳，
      // 保证画面是一个连通的关系网，而不是整章几百个互不相连的孤立点。
      selected = new Set([focus])
      const adjacency = new Map<string, Set<string>>()
      for (const rel of relations) {
        if (!adjacency.has(rel.source)) adjacency.set(rel.source, new Set())
        if (!adjacency.has(rel.target)) adjacency.set(rel.target, new Set())
        adjacency.get(rel.source)?.add(rel.target)
        adjacency.get(rel.target)?.add(rel.source)
      }
      const frontier = [...(adjacency.get(focus) ?? [])]
        .sort((a, b) => (degree.get(b) ?? 0) - (degree.get(a) ?? 0))
      for (const name of frontier.slice(0, maxNodes - 1)) selected.add(name)

      while (selected.size < maxNodes) {
        const next = [...selected]
          .flatMap((name) => [...(adjacency.get(name) ?? [])])
          .filter((name) => !selected.has(name))
          .sort((a, b) => (degree.get(b) ?? 0) - (degree.get(a) ?? 0))
        if (next.length === 0) break
        for (const name of next.slice(0, maxNodes - selected.size)) selected.add(name)
      }
    } else {
      selected = new Set(
        [...nodes]
          .sort((a, b) => (degree.get(b.name) ?? 0) - (degree.get(a.name) ?? 0)
            || a.name.localeCompare(b.name, 'zh-Hans-CN'))
          .slice(0, maxNodes)
          .map((node) => node.name),
      )
    }
    const kept = nodes.filter((node) => selected.has(node.name))
    const names = new Set(kept.map((node) => node.name))
    return {
      nodes: kept,
      relations: relations.filter((rel) => names.has(rel.source) && names.has(rel.target)),
      hiddenCount: nodes.length - kept.length,
    }
  }

  const sectionGroups = new Map<string, KgNodeView[]>()
  for (const node of nodes) {
    const rawSection = normalizeDisplayLabel(node.chapter ?? node.provenance?.section ?? '')
    const section = rawSection || `__doc__${node.provenance?.doc ?? 'unknown'}`
    const bucket = sectionGroups.get(section) ?? []
    bucket.push(node)
    sectionGroups.set(section, bucket)
  }

  const sectionsByChapter = new Map<string, string[]>()
  const sectionDegree = new Map<string, number>()
  for (const [section, bucket] of sectionGroups) {
    const chapter = nodeChapterOf(bucket[0])
    const list = sectionsByChapter.get(chapter) ?? []
    list.push(section)
    sectionsByChapter.set(chapter, list)
    sectionDegree.set(
      section,
      Math.max(...bucket.map((node) => degree.get(node.name) ?? 0)),
    )
  }
  for (const [chapter, sections] of sectionsByChapter) {
    sections.sort(
      (a, b) => (sectionDegree.get(b) ?? 0) - (sectionDegree.get(a) ?? 0)
        || a.localeCompare(b, 'zh-Hans-CN', { numeric: true }),
    )
    sectionsByChapter.set(chapter, sections)
  }

  const selectedNames = new Set<string>()
  const selectedSections = new Set<string>()
  const sectionCursor = new Map<string, number>()
  const sectionRounds = new Map<string, number>()
  const chapters = [...sectionsByChapter.keys()].sort(
    (a, b) => chapterOrderOf(a) - chapterOrderOf(b) || a.localeCompare(b, 'zh-Hans-CN'),
  )
  const totalSections = sectionGroups.size

  // 第一轮：按章轮转，每章每次选一个节，直到每个节都拿到 1 个代表。
  while (selectedNames.size < maxNodes && selectedSections.size < totalSections) {
    let chosenChapter: string | null = null
    let chosenRatio = Number.POSITIVE_INFINITY
    for (const chapter of chapters) {
      const total = sectionsByChapter.get(chapter)?.length ?? 0
      const picked = sectionCursor.get(chapter) ?? 0
      if (picked >= total) continue
      const ratio = picked / Math.max(1, total)
      if (ratio < chosenRatio) {
        chosenRatio = ratio
        chosenChapter = chapter
      }
    }
    if (!chosenChapter) break
    const cursor = sectionCursor.get(chosenChapter) ?? 0
    const section = sectionsByChapter.get(chosenChapter)?.[cursor]
    if (!section) break
    sectionCursor.set(chosenChapter, cursor + 1)
    selectedSections.add(section)
    const bucket = [...(sectionGroups.get(section) ?? [])].sort(
      (a, b) => (degree.get(b.name) ?? 0) - (degree.get(a.name) ?? 0)
        || a.name.localeCompare(b.name, 'zh-Hans-CN'),
    )
    if (bucket[0]) selectedNames.add(bucket[0].name)
  }

  // 第二轮：节点预算还有余量时，按节轮转补第 2、3… 个节点。
  let round = 1
  while (selectedNames.size < maxNodes) {
    let added = false
    for (const section of selectedSections) {
      if (selectedNames.size >= maxNodes) break
      const bucket = [...(sectionGroups.get(section) ?? [])].sort(
        (a, b) => (degree.get(b.name) ?? 0) - (degree.get(a.name) ?? 0)
          || a.name.localeCompare(b.name, 'zh-Hans-CN'),
      )
      const index = sectionRounds.get(section) ?? 1
      if (index < bucket.length) {
        selectedNames.add(bucket[index].name)
        sectionRounds.set(section, index + 1)
        added = true
      }
    }
    round += 1
    if (!added || round > 20) break
  }

  // 选中节点与直接邻域优先保留；但高度数枢纽可能有 100+ 邻居，
  // 只保留度数最高的一批，避免一选中就突破渲染上限。
  const focus = options.focus
  const protectedNames = new Set<string>()
  if (focus && nodes.some((node) => node.name === focus)) {
    selectedNames.add(focus)
    protectedNames.add(focus)
    const neighbors = new Set<string>()
    for (const rel of relations) {
      if (rel.source === focus) neighbors.add(rel.target)
      if (rel.target === focus) neighbors.add(rel.source)
    }
    const rankedNeighbors = [...neighbors]
      .sort((a, b) => (degree.get(b) ?? 0) - (degree.get(a) ?? 0))
      .slice(0, Math.max(0, maxNodes - 1))
    for (const name of rankedNeighbors) {
      selectedNames.add(name)
      protectedNames.add(name)
    }
  }

  while (selectedNames.size > maxNodes) {
    const removable = [...selectedNames]
      .filter((name) => !protectedNames.has(name))
      .sort((a, b) => (degree.get(a) ?? 0) - (degree.get(b) ?? 0))
    if (removable.length === 0) break
    selectedNames.delete(removable[0])
  }

  const kept = nodes.filter((node) => selectedNames.has(node.name))
  const names = new Set(kept.map((node) => node.name))
  const keptRelations = relations.filter(
    (rel) => names.has(rel.source) && names.has(rel.target),
  )
  return { nodes: kept, relations: keptRelations, hiddenCount: nodes.length - kept.length }
}
