/** 图谱邻接分组：把选中节点的直接关系按学习语义拆成前驱 / 后继 / 包含 / 并列 / 相关五组。 */

export interface Peer {
  name: string
  type: string
  direction: 'in' | 'out'
}

export interface PeerGroups {
  predecessors: Peer[]
  successors: Peer[]
  contains: Peer[]
  sibling: Peer[]
  related: Peer[]
}

export interface PeerNode {
  name: string
}

export interface PeerRelation {
  source: string
  target: string
  type: string
}

const EMPTY_GROUPS: PeerGroups = {
  predecessors: [],
  successors: [],
  contains: [],
  sibling: [],
  related: [],
}

/**
 * 计算选中节点的直接邻接分组。
 * - PRECEDES：边指向本节点为前驱，本节点指出去为后继；
 * - 同一关系类型 + 邻接节点去重；
 * - 邻接端点不在节点集合内时忽略（悬空边）。
 */
export function groupPeers(
  nodes: PeerNode[],
  relations: PeerRelation[],
  selectedName: string | null,
): PeerGroups {
  const groups: PeerGroups = {
    predecessors: [],
    successors: [],
    contains: [],
    sibling: [],
    related: [],
  }
  if (!selectedName) return groups

  const byName = new Set(nodes.map((n) => n.name))
  const seen = new Set<string>()

  for (const rel of relations) {
    const isSource = rel.source === selectedName
    const isTarget = rel.target === selectedName
    if (!isSource && !isTarget) continue
    const peerName = isSource ? rel.target : rel.source
    if (!byName.has(peerName)) continue

    const dedupeKey = `${rel.type}-${peerName}`
    if (seen.has(dedupeKey)) continue
    seen.add(dedupeKey)

    const peer: Peer = { name: peerName, type: rel.type, direction: isSource ? 'out' : 'in' }
    if (rel.type === 'PRECEDES') {
      if (isTarget) groups.predecessors.push(peer)
      else groups.successors.push(peer)
    } else if (rel.type === 'CONTAINS' || rel.type === 'INCLUDES') {
      groups.contains.push(peer)
    } else if (rel.type === 'SIBLING') {
      groups.sibling.push(peer)
    } else {
      groups.related.push(peer)
    }
  }
  return groups
}

export function emptyPeerGroups(): PeerGroups {
  return {
    predecessors: [...EMPTY_GROUPS.predecessors],
    successors: [...EMPTY_GROUPS.successors],
    contains: [...EMPTY_GROUPS.contains],
    sibling: [...EMPTY_GROUPS.sibling],
    related: [...EMPTY_GROUPS.related],
  }
}
