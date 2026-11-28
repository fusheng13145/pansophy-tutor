/** 图谱本体词表与展示标签：节点类型、关系类型、节点状态的受控取值与中文文案。 */

export const NODE_CATEGORIES: string[] = ['COURSE', 'CHAPTER', 'CONCEPT', 'SUB_CONCEPT']

export const RELATION_TYPES: string[] = [
  'CONTAINS',
  'INCLUDES',
  'IS_A',
  'BELONGS_TO',
  'USED_FOR',
  'PRECEDES',
  'SIBLING',
  'RELATED',
]

export const NODE_TYPE_TEXT: Record<string, string> = {
  COURSE: '课程',
  CHAPTER: '章',
  SECTION: '节',
  CONCEPT: '知识点',
  SUB_CONCEPT: '子知识点',
  AGGREGATE: '更多知识点',
}

export const RELATION_TEXT: Record<string, string> = {
  CONTAINS: '包含',
  INCLUDES: '包括',
  IS_A: '是',
  BELONGS_TO: '属于',
  USED_FOR: '用于',
  PRECEDES: '前驱',
  SIBLING: '并列',
  RELATED: '关联',
}

export const KG_STATUS_TEXT: Record<string, string> = {
  CANDIDATE: '候选',
  PENDING: '待校验',
  APPROVED: '已确认',
}

/** 受控取值 → 中文文案；未登记取值原样回退，空值显示占位符。 */
export function labelOf(map: Record<string, string>, key: string | null | undefined): string {
  if (key == null || key === '') return '—'
  return map[key] ?? key
}
