import request from './request'
import type { ApiResponse, ChapterView, CourseView } from './types'

/** 查询全部课程（认证可见），供文档归属选择。 */
export function fetchCourses() {
  return request.get<unknown, ApiResponse<CourseView[]>>('/courses')
}

/** 查询指定课程下的章节，扁平返回，按排序序号排列。 */
export function fetchChapters(courseId: number) {
  return request.get<unknown, ApiResponse<ChapterView[]>>(`/courses/${courseId}/chapters`)
}
