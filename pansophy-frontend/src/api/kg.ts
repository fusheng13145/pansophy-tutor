import request from './request'
import type { ApiResponse, KgNodeGraph, KgRelationGraph } from './types'

/** 查询课程图谱节点（VZ-1 / VZ-2）；status 可选，按治理状态过滤。 */
export function fetchKgNodes(courseId: number, status?: string) {
  return request.get<unknown, ApiResponse<KgNodeGraph>>(`/courses/${courseId}/kg/nodes`, {
    params: status ? { status } : {},
  })
}

/** 查询课程图谱关系边（VZ-3）。 */
export function fetchKgRelations(courseId: number) {
  return request.get<unknown, ApiResponse<KgRelationGraph>>(`/courses/${courseId}/kg/relations`)
}
