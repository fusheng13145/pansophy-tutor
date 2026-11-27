/** 审计日志与 AI 用量的展示标签、状态色调映射；未登记取值原样回退，不猜语义。 */

export const ACTION_TEXT: Record<string, string> = {
  CREATE: '新增',
  UPDATE: '更新',
  DELETE: '删除',
  STATE_CHANGE: '状态变更',
  IMPORT: '导入',
  EXPORT: '导出',
  EXECUTE: '执行',
}

export const AI_SCENE_TEXT: Record<string, string> = {
  QA_ASK: '课程问答',
  QA_CONTINUE: '追问续聊',
}

/** 状态语义色调：成功/可用、失败/不可用、其余未知。 */
export type Tone = 'up' | 'down' | 'unknown'

export function toneOf(status: string | null | undefined): Tone {
  const key = String(status ?? '').toUpperCase()
  if (key === 'SUCCESS' || key === 'UP') return 'up'
  if (key === 'FAILED' || key === 'FAILURE' || key === 'DOWN' || key === 'LOCKED') return 'down'
  return 'unknown'
}

export function labelOf(map: Record<string, string>, key: string | null | undefined): string {
  if (key == null || key === '') return '—'
  return map[key] ?? key
}
