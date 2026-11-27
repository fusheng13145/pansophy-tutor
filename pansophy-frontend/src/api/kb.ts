import request from './request'
import type {
  ApiResponse,
  DocumentVersionView,
  DocumentView,
  KgNodeView,
  PageResult,
  UploadSessionView,
} from './types'

const TIMEOUTS = {
  /** 单文件上传会同步触发解析入库，后端入库读超时 300s（本机 Ollama 更慢）。 */
  ingest: 360000,
  /** 单片上传（≤10MB）只落对象存储，不触发解析。 */
  chunk: 90000,
  complete: 360000,
}

export interface DocumentQuery {
  courseId?: number
  chapterId?: number
  keyword?: string
  page?: number
  size?: number
}

export function fetchDocuments(params: DocumentQuery) {
  return request.get<unknown, ApiResponse<PageResult<DocumentView>>>('/documents', { params })
}

export function uploadDocument(payload: {
  file: File
  courseId: number
  chapterId?: number
}) {
  const form = new FormData()
  form.append('file', payload.file)
  form.append('courseId', String(payload.courseId))
  if (payload.chapterId != null) {
    form.append('chapterId', String(payload.chapterId))
  }
  return request.post<unknown, ApiResponse<DocumentView>>('/documents', form, {
    timeout: TIMEOUTS.ingest,
  })
}

export function updateDocument(id: number, payload: { title?: string; chapterId?: number | null }) {
  return request.put<unknown, ApiResponse<DocumentView>>(`/documents/${id}`, payload)
}

export function deleteDocument(id: number) {
  return request.delete<unknown, ApiResponse<null>>(`/documents/${id}`)
}

/** 替换文档内容并递增版本（KB-3）。 */
export function replaceDocument(id: number, file: File) {
  const form = new FormData()
  form.append('file', file)
  return request.post<unknown, ApiResponse<DocumentView>>(`/documents/${id}/versions`, form, {
    timeout: TIMEOUTS.ingest,
  })
}

/** 查询文档版本历史（KB-4）。 */
export function fetchDocumentVersions(id: number) {
  return request.get<unknown, ApiResponse<DocumentVersionView[]>>(`/documents/${id}/versions`)
}

/** 文档→知识点反向回溯（T6.13）：该文档为来源的图谱节点。 */
export function fetchDocumentKnowledgePoints(id: number) {
  return request.get<unknown, ApiResponse<KgNodeView[]>>(`/documents/${id}/knowledge-points`)
}

/** 初始化分片上传会话（T6.12）。 */
export function createUploadSession(payload: {
  fileName: string
  fileSize: number
  courseId: number
  chapterId?: number
  chunkSize?: number
}) {
  return request.post<unknown, ApiResponse<UploadSessionView>>('/documents/uploads', payload)
}

export function fetchUploadSessions(params: { courseId?: number; status?: string }) {
  return request.get<unknown, ApiResponse<UploadSessionView[]>>('/documents/uploads', { params })
}

export function fetchUploadSession(id: number) {
  return request.get<unknown, ApiResponse<UploadSessionView>>(`/documents/uploads/${id}`)
}

export function uploadDocumentChunk(id: number, index: number, chunk: Blob) {
  const form = new FormData()
  form.append('file', chunk, `chunk-${index}`)
  return request.post<unknown, ApiResponse<UploadSessionView>>(
    `/documents/uploads/${id}/chunks/${index}`,
    form,
    { timeout: TIMEOUTS.chunk },
  )
}

export function completeUploadSession(id: number) {
  return request.post<unknown, ApiResponse<UploadSessionView>>(
    `/documents/uploads/${id}/complete`,
    undefined,
    { timeout: TIMEOUTS.complete },
  )
}

export function abortUploadSession(id: number) {
  return request.delete<unknown, ApiResponse<UploadSessionView>>(`/documents/uploads/${id}`)
}
