import request from './request'
import type {
  ApiResponse,
  KgCatalog,
  KgMergePayload,
  KgNodeCreatePayload,
  KgNodeGraph,
  KgNodeUpdatePayload,
  KgRelationGraph,
  KgRelationPayload,
  KgStatusPayload,
  KgSubgraph,
} from './types'

/** 查询课程图谱节点（VZ-1 / CR-1）；status 可选，按治理状态过滤。 */
export function fetchKgNodes(courseId: number, status?: string) {
  return request.get<unknown, ApiResponse<KgNodeGraph>>(`/courses/${courseId}/kg/nodes`, {
    params: status ? { status } : {},
  })
}

/** 查询课程图谱关系边（VZ-3 / CR-5）。 */
export function fetchKgRelations(courseId: number) {
  return request.get<unknown, ApiResponse<KgRelationGraph>>(`/courses/${courseId}/kg/relations`)
}

/** 服务端子图：overview 抽样、chapter 邻域、browse 分页窗口。 */
export function fetchKgSubgraph(
  courseId: number,
  params: {
    mode: 'overview' | 'chapter' | 'browse'
    chapter?: string
    page?: number
    pageSize?: number
    anchor?: string
  },
) {
  return request.get<unknown, ApiResponse<KgSubgraph>>(`/courses/${courseId}/kg/subgraph`, {
    params,
  })
}

/** 服务端目录树：章 / 节计数与每节代表知识点。 */
export function fetchKgCatalog(courseId: number, params: { chapter?: string; maxSamples?: number } = {}) {
  return request.get<unknown, ApiResponse<KgCatalog>>(`/courses/${courseId}/kg/catalog`, {
    params,
  })
}

/** 手动录入知识点（CR-2）。 */
export function createKgNode(courseId: number, payload: KgNodeCreatePayload) {
  return request.post<unknown, ApiResponse<unknown>>(`/courses/${courseId}/kg/nodes`, payload)
}

/** 编辑知识点：改名、定义、别名与归属章节（CR-3）。 */
export function updateKgNode(courseId: number, name: string, payload: KgNodeUpdatePayload) {
  return request.put<unknown, ApiResponse<unknown>>(
    `/courses/${courseId}/kg/nodes/${encodeURIComponent(name)}`,
    payload,
  )
}

/** 删除知识点并级联清理其关联关系（CR-4）。 */
export function deleteKgNode(courseId: number, name: string) {
  return request.delete<unknown, ApiResponse<unknown>>(
    `/courses/${courseId}/kg/nodes/${encodeURIComponent(name)}`,
  )
}

/** 知识点状态流转：CANDIDATE / PENDING / APPROVED（KG-6）。 */
export function changeKgNodeStatus(courseId: number, name: string, payload: KgStatusPayload) {
  return request.post<unknown, ApiResponse<unknown>>(
    `/courses/${courseId}/kg/nodes/${encodeURIComponent(name)}/status`,
    payload,
  )
}

/** 同义 / 重复知识点合并（CR-3）。 */
export function mergeKgNodes(courseId: number, payload: KgMergePayload) {
  return request.post<unknown, ApiResponse<unknown>>(`/courses/${courseId}/kg/merge`, payload)
}

/** 手动建立关系（CR-6）。 */
export function createKgRelation(courseId: number, payload: KgRelationPayload) {
  return request.post<unknown, ApiResponse<unknown>>(`/courses/${courseId}/kg/relations`, payload)
}

/** 调整已有关系的类型与依据（CR-6）。 */
export function updateKgRelation(courseId: number, payload: KgRelationPayload) {
  return request.put<unknown, ApiResponse<unknown>>(`/courses/${courseId}/kg/relations`, payload)
}

/** 移除关系（CR-7）。 */
export function deleteKgRelation(courseId: number, source: string, target: string) {
  return request.delete<unknown, ApiResponse<unknown>>(`/courses/${courseId}/kg/relations`, {
    params: { source, target },
  })
}
