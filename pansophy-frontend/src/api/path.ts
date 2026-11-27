import request from './request'
import type { ApiResponse, PathPlanView } from './types'

/** 生成或刷新学习路径（LP-1 ~ LP-3）：学生落库复用，教师只读预览。 */
export function generatePath(courseId: number, target: string) {
  return request.post<unknown, ApiResponse<PathPlanView>>(
    `/courses/${courseId}/learning-paths`,
    { target },
  )
}

/** 回读当前学生在该课程的最新路径与学习状态（LP-4）。 */
export function fetchMyPath(courseId: number) {
  return request.get<unknown, ApiResponse<PathPlanView>>(
    `/courses/${courseId}/learning-paths`,
  )
}

/** 更新路径节点学习状态（LP-4）。 */
export function updatePathNodeStatus(courseId: number, nodeRef: string, status: string) {
  return request.put<unknown, ApiResponse<null>>(
    `/courses/${courseId}/learning-paths/nodes/${encodeURIComponent(nodeRef)}/status`,
    { status },
  )
}
