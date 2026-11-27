import { describe, expect, it } from 'vitest'
import { labelOf as kgLabelOf, NODE_TYPE_TEXT, RELATION_TEXT } from '@/kg/labels'
import { ACTION_TEXT, labelOf as adminLabelOf, toneOf, AI_SCENE_TEXT } from '@/admin/labels'

describe('kg labels', () => {
  it('已知类型返回中文文案', () => {
    expect(kgLabelOf(NODE_TYPE_TEXT, 'CONCEPT')).toBe('知识点')
    expect(kgLabelOf(RELATION_TEXT, 'PRECEDES')).toBe('前驱')
  })

  it('未登记取值原样回退，空值显示占位符', () => {
    expect(kgLabelOf(NODE_TYPE_TEXT, 'UNKNOWN_TYPE')).toBe('UNKNOWN_TYPE')
    expect(kgLabelOf(NODE_TYPE_TEXT, null)).toBe('—')
    expect(kgLabelOf(NODE_TYPE_TEXT, '')).toBe('—')
  })
})

describe('admin toneOf', () => {
  it('成功 / 可用为 up', () => {
    expect(toneOf('SUCCESS')).toBe('up')
    expect(toneOf('UP')).toBe('up')
  })

  it('失败 / 不可用为 down', () => {
    expect(toneOf('FAILED')).toBe('down')
    expect(toneOf('FAILURE')).toBe('down')
    expect(toneOf('DOWN')).toBe('down')
  })

  it('未知或空值为 unknown', () => {
    expect(toneOf(null)).toBe('unknown')
    expect(toneOf('')).toBe('unknown')
    expect(toneOf('LOCKED')).toBe('down')
  })
})

describe('admin labels', () => {
  it('动作与场景标签回退', () => {
    expect(adminLabelOf(ACTION_TEXT, 'CREATE')).toBe('新增')
    expect(adminLabelOf(AI_SCENE_TEXT, 'QA_ASK')).toBe('课程问答')
    expect(adminLabelOf(ACTION_TEXT, 'CUSTOM')).toBe('CUSTOM')
    expect(adminLabelOf(AI_SCENE_TEXT, null)).toBe('—')
  })
})
