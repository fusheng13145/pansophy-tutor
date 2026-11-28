import { describe, expect, it } from 'vitest'
import { catalogToTree } from '@/kg/layout'
import type { KgCatalog } from '@/api/types'

const catalog = {
  chapter: null,
  chapterName: '未归类',
  totalNodes: 9,
  totalRelations: 0,
  relationTypeCounts: {},
  chapters: [
    {
      code: '4',
      name: '第4章 网络层',
      knowledgeCount: 9,
      sections: [
        {
          name: '4.2.1 IP 地址',
          knowledgeCount: 6,
          samples: [
            { name: 'IP 地址', type: 'CONCEPT' },
            { name: '子网掩码', type: 'CONCEPT' },
          ],
        },
        {
          name: '4.2.2 IP 数据报',
          knowledgeCount: 3,
          samples: [
            { name: '首部长度', type: 'CONCEPT' },
          ],
        },
      ],
    },
  ],
} as unknown as KgCatalog

describe('catalogToTree', () => {
  it('把服务端目录映射为课程 / 章 / 节 / 代表知识点，并折叠剩余数量', () => {
    const roots = catalogToTree(catalog, '计算机网络')

    expect(roots).toHaveLength(1)
    expect(roots[0]).toMatchObject({ name: '计算机网络', type: 'COURSE' })
    const chapter = roots[0].children?.[0]
    expect(chapter).toMatchObject({
      name: '第4章 网络层',
      type: 'CHAPTER',
      code: '4',
      knowledgeCount: 9,
    })
    const firstSection = chapter?.children?.[0]
    expect(firstSection).toMatchObject({
      name: '4.2.1 IP 地址',
      type: 'SECTION',
      sectionKey: '4|4.2.1 IP 地址',
      knowledgeCount: 6,
    })
    expect(firstSection?.children?.map((item) => item.name)).toEqual([
      'IP 地址',
      '子网掩码',
      '其余 4 个知识点',
    ])
    expect(firstSection?.children?.[2]).toMatchObject({ type: 'AGGREGATE', aggregate: true })
  })

  it('样本数等于小节总数时不再生成聚合节点', () => {
    const roots = catalogToTree({
      ...catalog,
      chapters: [
        {
          ...catalog.chapters[0],
          sections: [
            {
              name: '4.2.2 IP 数据报',
              knowledgeCount: 1,
              samples: [{ name: '首部长度', type: 'CONCEPT' }],
            },
          ],
        },
      ],
    })

    const section = roots[0].children?.[0].children?.[0]
    expect(section?.children).toHaveLength(1)
    expect(section?.children?.[0].name).toBe('首部长度')
  })
})
