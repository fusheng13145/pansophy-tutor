import type { KgNodeView } from '@/api/types'

/** 服务端目录树响应（只含计数与每节代表知识点，不再含全量节点）。 */
export interface KgCatalogLike {
  chapters: Array<{
    code: string
    name: string
    knowledgeCount: number
    sections: Array<{
      name: string
      knowledgeCount: number
      samples: Array<Pick<KgNodeView, 'name' | 'type'>>
    }>
  }>
}

/** 层次树节点：课程 → 章 → 节 → 代表知识点。 */
export interface KgTreeNode {
  name: string
  type: string
  children?: KgTreeNode[]
  /** 该节真实知识点总数，用于树上显示“N 个知识点”。 */
  knowledgeCount?: number
  /** 节节点；没有它时为章或课程节点。 */
  sectionKey?: string
  /** 章编码（1~9 / A~C），供点击下钻时作为服务端过滤条件。 */
  code?: string
  /** 超量知识点聚合节点，不参与点击选中。 */
  aggregate?: boolean
}

/**
 * 把服务端目录直接映射成 ECharts 树，不再由前端从全量节点聚合。
 * 每节只带 `maxSamples` 个代表知识点，剩余数量折叠为一个聚合节点。
 */
export function catalogToTree(catalog: KgCatalogLike, courseName = '课程知识图谱'): KgTreeNode[] {
  const root: KgTreeNode = {
    name: courseName,
    type: 'COURSE',
    children: [],
  }
  for (const chapter of catalog.chapters) {
    const chapterNode: KgTreeNode = {
      name: chapter.name,
      type: 'CHAPTER',
      code: chapter.code,
      knowledgeCount: chapter.knowledgeCount,
      children: [],
    }
    for (const section of chapter.sections) {
      const samples = section.samples ?? []
      const sectionNode: KgTreeNode = {
        name: section.name,
        type: 'SECTION',
        sectionKey: `${chapter.code}|${section.name}`,
        knowledgeCount: section.knowledgeCount,
        children: samples.map((node) => ({
          name: node.name,
          type: node.type,
          children: [],
        })),
      }
      const rest = section.knowledgeCount - samples.length
      if (rest > 0) {
        sectionNode.children?.push({
          name: `其余 ${rest} 个知识点`,
          type: 'AGGREGATE',
          aggregate: true,
        })
      }
      chapterNode.children?.push(sectionNode)
    }
    root.children?.push(chapterNode)
  }
  return [root]
}
