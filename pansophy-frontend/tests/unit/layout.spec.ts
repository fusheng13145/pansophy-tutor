import { describe, expect, it } from 'vitest'
import { buildCatalogTree, chapterGroupOf, sampleDenseGraph } from '@/kg/layout'
import type { KgNodeView, KgRelationView } from '@/api/types'

function node(name: string, type: string, chapter: string | null = null): KgNodeView {
  return {
    type,
    name,
    definition: null,
    aliases: [],
    chapter,
    order_index: null,
    status: 'APPROVED',
    course_ref: 'CS101',
    chapter_ref: null,
    provenance: null,
  }
}

function rel(source: string, target: string, type = 'CONTAINS'): KgRelationView {
  return { source, target, type, raw_label: null, confidence: null, provenance: null }
}

describe('chapterGroupOf', () => {
  it('chapterGroupOf 把编号章节归到章，并对无编号章节保留原值', () => {
    expect(chapterGroupOf('4.2.2 IP地址（续）')).toBe('第4章 网络层')
    expect(chapterGroupOf('第 5 章 传输层')).toBe('第5章 传输层')
    expect(chapterGroupOf('计算机网络_第4章.txt')).toBe('第4章 网络层')
    expect(chapterGroupOf(null)).toBeNull()
  })
})

describe('buildCatalogTree', () => {
  it('按章 / 节生成目录树，并把每节知识点限制为 4 个代表节点', () => {
    const nodes = [
      ...Array.from({ length: 6 }, (_, i) => node(`安全概念${i}`, 'CONCEPT', '7.1.1 网络安全问题')),
      node('TCP', 'CONCEPT', '5.3.1 TCP 的连接'),
      node('UDP', 'CONCEPT', '5.2.1 UDP 概述'),
    ]
    const relations = [
      rel('TCP', 'UDP'),
      ...Array.from({ length: 6 }, (_, i) => rel('TCP', `安全概念${i}`)),
    ]

    const roots = buildCatalogTree(nodes, relations, { courseName: '计算机网络' })

    expect(roots).toHaveLength(1)
    expect(roots[0].name).toBe('计算机网络')
    expect(roots[0].children?.map((chapter) => chapter.name)).toEqual([
      '第5章 传输层',
      '第7章 网络安全',
    ])
    const chapter5 = roots[0].children?.[0]
    expect(chapter5?.children?.map((section) => section.name)).toEqual([
      '5.2.1 UDP 概述',
      '5.3.1 TCP 的连接',
    ])
    expect(chapter5?.knowledgeCount).toBe(2)

    const chapter7 = roots[0].children?.[1]
    const section = chapter7?.children?.[0]
    expect(section?.knowledgeCount).toBe(6)
    expect(section?.children).toHaveLength(5)
    expect(section?.children?.[4]).toMatchObject({
      name: '其余 2 个知识点',
      type: 'AGGREGATE',
      aggregate: true,
    })
  })

  it('缺少 chapter 时按来源文档归章', () => {
    const missing = node('TCP', 'CONCEPT', null)
    missing.provenance = {
      doc: '计算机网络_第5章.txt',
      section: null,
      chunk_index: 1,
      evidence: null,
    }
    const roots = buildCatalogTree([missing], [], { courseName: '计算机网络' })
    const chapter = roots[0].children?.[0]

    expect(chapter?.name).toBe('第5章 传输层')
    expect(chapter?.children?.[0].name).toBe('本章知识点')
    expect(chapter?.children?.[0].children?.[0].name).toBe('TCP')
  })
})

describe('sampleDenseGraph', () => {
  it('按章保底抽样，节点不超上限且每章都有代表', () => {
    const nodes = [
      ...Array.from({ length: 20 }, (_, i) => node(`传输概念${i}`, 'CONCEPT', '5.1.1 运输层')),
      ...Array.from({ length: 20 }, (_, i) => node(`网络概念${i}`, 'CONCEPT', '4.2.1 网络层')),
    ]
    const relations = [
      ...Array.from({ length: 20 }, (_, i) => rel('传输概念0', `传输概念${i}`)),
      ...Array.from({ length: 20 }, (_, i) => rel('网络概念0', `网络概念${i}`)),
    ]

    const slice = sampleDenseGraph(nodes, relations, { maxNodes: 10 })
    const chapters = new Set(slice.nodes.map((item) => chapterGroupOf(item.chapter)))

    expect(slice.nodes.length).toBeLessThanOrEqual(10)
    expect(chapters.has('第5章 传输层')).toBe(true)
    expect(chapters.has('第4章 网络层')).toBe(true)
    expect(slice.relations.length).toBeGreaterThan(0)
    expect(slice.hiddenCount).toBe(nodes.length - slice.nodes.length)
  })

  it('hub 策略生成连通的一跳邻居图', () => {
    const nodes = [
      node('中心', 'CONCEPT', '1.1.1 概述'),
      ...Array.from({ length: 12 }, (_, i) => node(`邻居${i}`, 'CONCEPT', `1.1.${i + 2} 小节`)),
      node('无关', 'CONCEPT', '9.1.1 无线'),
    ]
    const relations = Array.from({ length: 12 }, (_, i) => rel('中心', `邻居${i}`))
    const slice = sampleDenseGraph(nodes, relations, {
      maxNodes: 6,
      focus: '中心',
      strategy: 'hub',
    })

    expect(slice.nodes.length).toBe(6)
    expect(slice.nodes.some((item) => item.name === '中心')).toBe(true)
    expect(slice.nodes.some((item) => item.name === '无关')).toBe(false)
    expect(slice.relations.length).toBe(5)
  })

  it('选中节点与直接邻域不会被抽样掉', () => {
    const nodes = Array.from({ length: 30 }, (_, i) => node(`概念${i}`, 'CONCEPT', '第1章 概述'))
    const relations = Array.from({ length: 29 }, (_, i) => rel('概念29', `概念${i}`))
    const slice = sampleDenseGraph(nodes, relations, { maxNodes: 5, focus: '概念29' })

    expect(slice.nodes.some((item) => item.name === '概念29')).toBe(true)
    expect(slice.nodes.some((item) => item.name === '概念0')).toBe(true)
  })
})

