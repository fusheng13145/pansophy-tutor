import { describe, expect, it } from 'vitest'
import { groupPeers, type PeerRelation, type PeerNode } from '@/kg/peers'

const nodes: PeerNode[] = [{ name: 'A' }, { name: 'B' }, { name: 'C' }, { name: 'D' }, { name: 'E' }]

const relations: PeerRelation[] = [
  { source: 'A', target: 'B', type: 'PRECEDES' },
  { source: 'A', target: 'C', type: 'CONTAINS' },
  { source: 'C', target: 'D', type: 'SIBLING' },
  { source: 'C', target: 'E', type: 'RELATED' },
  // 悬空边：端点不在节点集合内，应被忽略
  { source: 'X', target: 'Y', type: 'RELATED' },
]

describe('groupPeers', () => {
  it('未选中节点时返回空组', () => {
    const groups = groupPeers(nodes, relations, null)
    expect(groups.predecessors).toHaveLength(0)
    expect(groups.successors).toHaveLength(0)
    expect(groups.contains).toHaveLength(0)
    expect(groups.sibling).toHaveLength(0)
    expect(groups.related).toHaveLength(0)
  })

  it('PRECEDES 按方向区分前驱与后继', () => {
    const byB = groupPeers(nodes, relations, 'B')
    expect(byB.predecessors.map((p) => p.name)).toEqual(['A'])
    expect(byB.successors).toHaveLength(0)

    const byA = groupPeers(nodes, relations, 'A')
    expect(byA.successors.map((p) => p.name)).toEqual(['B'])
    expect(byA.predecessors).toHaveLength(0)
  })

  it('包含 / 并列 / 相关归入对应分组', () => {
    const byC = groupPeers(nodes, relations, 'C')
    expect(byC.contains.map((p) => p.name)).toEqual(['A'])
    expect(byC.sibling.map((p) => p.name)).toEqual(['D'])
    expect(byC.related.map((p) => p.name)).toEqual(['E'])
  })

  it('同类型同邻接节点去重', () => {
    const dup: PeerRelation[] = [
      { source: 'A', target: 'B', type: 'PRECEDES' },
      { source: 'A', target: 'B', type: 'PRECEDES' },
    ]
    const groups = groupPeers(nodes, dup, 'B')
    expect(groups.predecessors).toHaveLength(1)
  })

  it('记录方向：指出去为 out，指向本节点为 in', () => {
    const byA = groupPeers(nodes, relations, 'A')
    expect(byA.successors[0].direction).toBe('out')
    const byB = groupPeers(nodes, relations, 'B')
    expect(byB.predecessors[0].direction).toBe('in')
  })
})
