import type { KgNodeView, KgRelationView } from '@/api/types'

/** 层次树节点：课程 → 章节 → 知识点。 */
export interface KgTreeNode {
  name: string
  type: string
  children?: KgTreeNode[]
}

export interface CollapseOptions {
  /** 超过该节点数视为大图，默认 40。 */
  threshold?: number
  /** 是否启用折叠；关闭时原样返回。 */
  enabled?: boolean
  /** 当前选中节点：其直接邻域随选中展开（局部展开）。 */
  focus?: string | null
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
 */
export function buildHierarchy(
  nodes: KgNodeView[],
  relations: KgRelationView[],
): KgTreeNode[] {
  const byName = new Map(nodes.map((node) => [node.name, node]))
  const parentOf = new Map<string, string>()

  for (const rel of relations) {
    if (rel.type !== 'CONTAINS') continue
    if (!byName.has(rel.source) || !byName.has(rel.target)) continue
    if (!parentOf.has(rel.target)) parentOf.set(rel.target, rel.source)
  }

  const courseName = nodes.find((node) => node.type === 'COURSE')?.name ?? null
  const chapterNames = new Set(
    nodes.filter((node) => node.type === 'CHAPTER').map((node) => node.name),
  )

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

  const build = (node: KgNodeView): KgTreeNode => ({
    name: node.name,
    type: node.type,
    children: (childrenOf.get(node.name) ?? []).map(build),
  })

  const roots: KgTreeNode[] = []
  for (const node of nodes) {
    if (parentOf.has(node.name)) continue
    if (node.type === 'COURSE' || !courseName) {
      roots.push(build(node))
    }
  }
  return roots
}
