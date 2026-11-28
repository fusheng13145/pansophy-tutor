import { describe, expect, it } from 'vitest'
import { buildHierarchy, chapterGroupOf, collapseDenseGraph } from '@/kg/layout'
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

describe('buildHierarchy', () => {
  it('按课程、章节与 CONTAINS 关系组装层次树', () => {
    const nodes = [
      node('计算机网络', 'COURSE'),
      node('传输层', 'CHAPTER'),
      node('UDP协议', 'CONCEPT', '传输层'),
      node('网络分层', 'CONCEPT'),
      node('TCP协议', 'CONCEPT'),
    ]
    const relations = [
      rel('计算机网络', '传输层'),
      rel('传输层', 'TCP协议'),
    ]

    const roots = buildHierarchy(nodes, relations)

    expect(roots).toHaveLength(1)
    expect(roots[0].name).toBe('计算机网络')
    expect(roots[0].children?.map((c) => c.name)).toEqual(['传输层', '网络分层'])
    expect(roots[0].children?.[0].children?.map((c) => c.name)).toEqual(['UDP协议', 'TCP协议'])
  })

  it('无课程节点时章节作为根，孤立知识点不被丢弃', () => {
    const nodes = [node('传输层', 'CHAPTER'), node('UDP协议', 'CONCEPT', '传输层')]
    const roots = buildHierarchy(nodes, [])
    expect(roots.map((r) => r.name)).toEqual(['传输层'])
    expect(roots[0].children?.map((c) => c.name)).toEqual(['UDP协议'])
  })

  it('无课程 / 章节节点时按 chapter 合成课程根与章节点', () => {
    const nodes = [
      node('TCP', 'CONCEPT', '第 5 章 传输层'),
      node('UDP', 'CONCEPT', '第 5 章 传输层'),
      node('DNS', 'CONCEPT', null),
    ]
    const roots = buildHierarchy(nodes, [], { courseName: '计算机网络' })

    expect(roots).toHaveLength(1)
    expect(roots[0].name).toBe('计算机网络')
    const chapter = roots[0].children?.find((item) => item.type === 'CHAPTER')
    expect(chapter?.name).toBe('第 5 章 传输层')
    expect(chapter?.children?.map((item) => item.name)).toEqual(['TCP', 'UDP'])
    const unclassified = roots[0].children?.find((item) => item.name === '未归类知识点')
    expect(unclassified?.type).toBe('CHAPTER')
    expect(unclassified?.children?.map((item) => item.name)).toEqual(['DNS'])
  })

  it('带编号的 chapter 合成章 / 节 / 小节三级骨架', () => {
    const nodes = [
      node('IP地址', 'CONCEPT', '4.2.2 IP地址（续）'),
      node('IP数据报', 'CONCEPT', '4.2.1 IP数据报格式'),
      node('路由选择', 'CONCEPT', '4.3 路由选择协议'),
      node('DNS', 'CONCEPT', null),
    ]
    const roots = buildHierarchy(nodes, [], { courseName: '计算机网络' })
    const chapters = roots[0].children ?? []

    expect(chapters.map((item) => item.name)).toEqual(['第4章 网络层', '未归类知识点'])
    const chapter = chapters[0]
    expect(chapter.children?.map((item) => item.name)).toEqual(['4.2 节', '4.3 节'])
    const section = chapter.children?.[0]
    expect(section?.children?.map((item) => item.name)).toEqual([
      '4.2.2 IP地址',
      '4.2.1 IP数据报格式',
    ])
    expect(section?.children?.[0].children?.map((item) => item.name)).toEqual(['IP地址'])
    expect(chapter.children?.[1].children?.map((item) => item.name)).toEqual(['路由选择'])
  })

  it('chapterGroupOf 把编号章节归到章，并对无编号章节保留原值', () => {
    expect(chapterGroupOf('4.2.2 IP地址（续）')).toBe('第4章 网络层')
    expect(chapterGroupOf('第 5 章 传输层')).toBe('第 5 章 传输层')
    expect(chapterGroupOf(null)).toBeNull()
  })
})

describe('collapseDenseGraph', () => {
    const concepts = Array.from({ length: 39 }, (_, i) => node(`概念${i}`, 'CONCEPT'))
    const nodes = [
      node('计算机网络', 'COURSE'),
      node('传输层', 'CHAPTER'),
      node('应用层', 'CHAPTER'),
      ...concepts,
    ]
    const relations = [rel('计算机网络', '传输层'), rel('传输层', '概念0'), rel('传输层', '概念1')]

  it('大图只保留课程 / 章节骨架', () => {
    const slice = collapseDenseGraph(nodes, relations, { enabled: true })
    expect(slice.nodes.map((n) => n.name)).toEqual(['计算机网络', '传输层', '应用层'])
    expect(slice.relations).toHaveLength(1)
    expect(slice.hiddenCount).toBe(39)
  })

  it('选中节点时展开其直接邻域', () => {
    const slice = collapseDenseGraph(nodes, relations, { enabled: true, focus: '概念0' })
    expect(slice.nodes.map((n) => n.name)).toEqual(['计算机网络', '传输层', '应用层', '概念0'])
    expect(slice.hiddenCount).toBe(38)
  })

  it('关闭折叠或未超阈值时原样返回', () => {
    const all = collapseDenseGraph(nodes, relations, { enabled: false })
    expect(all.nodes).toHaveLength(nodes.length)
    expect(all.hiddenCount).toBe(0)
  })

  it('无课程 / 章节骨架时按度数保留枢纽节点，不返回空图', () => {
    const hub = node('核心概念', 'CONCEPT')
    const leaves = Array.from({ length: 80 }, (_, i) => node(`概念${i}`, 'CONCEPT', '第 1 章'))
    const allNodes = [hub, ...leaves]
    const links = leaves.map((leaf) => rel(hub.name, leaf.name))

    const slice = collapseDenseGraph(allNodes, links, { enabled: true })

    expect(slice.nodes.length).toBeGreaterThan(0)
    expect(slice.nodes.length).toBeLessThanOrEqual(40)
    expect(slice.nodes.some((item) => item.name === hub.name)).toBe(true)
    expect(slice.relations.length).toBeGreaterThan(0)
    expect(slice.hiddenCount).toBe(allNodes.length - slice.nodes.length)
  })
})
