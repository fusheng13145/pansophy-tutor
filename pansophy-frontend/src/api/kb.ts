import request from './request'
import type { ApiResponse, DocumentView, PageResult } from './types'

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
  return request.post<unknown, ApiResponse<DocumentView>>('/documents', form)
}

export function updateDocument(id: number, payload: { title?: string; chapterId?: number | null }) {
  return request.put<unknown, ApiResponse<DocumentView>>(`/documents/${id}`, payload)
}

export function deleteDocument(id: number) {
  return request.delete<unknown, ApiResponse<null>>(`/documents/${id}`)
}
