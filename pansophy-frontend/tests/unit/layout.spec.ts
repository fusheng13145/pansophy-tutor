import { describe, expect, it } from 'vitest'
import { buildHierarchy, collapseDenseGraph } from '@/kg/layout'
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
})
