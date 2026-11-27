import type { ConfigView } from '@/api/types'

export interface ConfigGroup {
  name: string
  items: ConfigView[]
}

/** 按后端返回顺序拆组；未填分组归入“未分组”，组内不再重排。 */
export function groupConfigs(items: ConfigView[]): ConfigGroup[] {
  const groups: ConfigGroup[] = []
  const index = new Map<string, number>()
  for (const item of items) {
    const name = item.configGroup?.trim() || '未分组'
    let position = index.get(name)
    if (position === undefined) {
      position = groups.length
      index.set(name, position)
      groups.push({ name, items: [] })
    }
    groups[position].items.push(item)
  }
  return groups
}
