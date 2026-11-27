import request from './request'
import type {
  ApiResponse,
  QaAskRequest,
  QaAskResponse,
  QaSessionDetail,
  QaSessionView,
} from './types'

/** 提交一轮问答（QA-1 / QA-5）：一次性返回完整答案与溯源；SSE 流式为后置联调项。
 * 后端引擎读超时为 60s，模型慢时 15s 默认超时会在答案返回前中断请求，故单独放宽。 */
export function askQuestion(payload: QaAskRequest) {
  return request.post<unknown, ApiResponse<QaAskResponse>>('/qa/ask', payload, { timeout: 90000 })
}

/** 当前用户的问答会话列表（QA-7）。 */
export function fetchQaSessions() {
  return request.get<unknown, ApiResponse<QaSessionView[]>>('/qa/sessions')
}

/** 会话详情与按时间升序的历史消息（QA-7）。 */
export function fetchQaSessionDetail(sessionId: string) {
  return request.get<unknown, ApiResponse<QaSessionDetail>>(`/qa/sessions/${sessionId}`)
}

/** 逻辑删除当前用户的会话（QA-7）。 */
export function deleteQaSession(sessionId: string) {
  return request.delete<unknown, ApiResponse<null>>(`/qa/sessions/${sessionId}`)
}
