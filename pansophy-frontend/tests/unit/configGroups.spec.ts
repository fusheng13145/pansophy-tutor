import { describe, expect, it } from 'vitest'
import { groupConfigs } from '@/admin/configGroups'
import type { ConfigView } from '@/api/types'

function config(configKey: string, configGroup: string | null): ConfigView {
  return {
    configKey,
    configGroup,
    sortOrder: 0,
    configType: 'STRING',
    description: null,
    isPublic: 1,
    value: null,
  }
}

describe('groupConfigs', () => {
  it('按后端顺序拆组且不重排组内条目', () => {
    const groups = groupConfigs([
      config('a', 'model'),
      config('b', 'security'),
      config('c', 'model'),
    ])

    expect(groups.map((group) => group.name)).toEqual(['model', 'security'])
    expect(groups[0].items.map((item) => item.configKey)).toEqual(['a', 'c'])
  })

  it('空分组归入未分组', () => {
    const groups = groupConfigs([config('a', null), config('b', '  ')])

    expect(groups).toHaveLength(1)
    expect(groups[0].name).toBe('未分组')
    expect(groups[0].items).toHaveLength(2)
  })
})
