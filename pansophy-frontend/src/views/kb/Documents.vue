<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useUserStore } from '@/stores/user'
import { deleteDocument, fetchDocuments, uploadDocument } from '@/api/kb'
import { fetchCourses, fetchChapters } from '@/api/course'
import type { ChapterView, CourseView, DocumentView } from '@/api/types'

const userStore = useUserStore()
const canManage = computed(() => ['ADMIN', 'TEACHER'].includes(userStore.role))

const records = ref<DocumentView[]>([])
const total = ref(0)
const error = ref('')
const keyword = ref('')
const uploading = ref(false)

const fileInput = ref<HTMLInputElement | null>(null)
const courses = ref<CourseView[]>([])
const chapters = ref<ChapterView[]>([])
const courseId = ref<number | null>(null)
const chapterId = ref<number | null>(null)

function formatSize(bytes: number | null): string {
  if (bytes == null) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

async function load() {
  error.value = ''
  try {
    const resp = await fetchDocuments({ keyword: keyword.value || undefined, page: 1, size: 20 })
    records.value = resp.data.records
    total.value = resp.data.total
  } catch (e) {
    error.value = e instanceof Error ? e.message : '加载文档失败'
  }
}

async function loadChapters(courseIdValue: number) {
  try {
    const resp = await fetchChapters(courseIdValue)
    chapters.value = resp.data
  } catch {
    chapters.value = []
  }
  chapterId.value = null
}

async function loadCourses() {
  try {
    const resp = await fetchCourses()
    courses.value = resp.data
    if (courses.value.length > 0) {
      courseId.value = courses.value[0].id
      await loadChapters(courseId.value)
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : '加载课程失败'
  }
}

async function onCourseChange() {
  if (courseId.value != null) {
    await loadChapters(courseId.value)
  }
}

function pickFile() {
  fileInput.value?.click()
}

async function onFilePicked(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  if (courseId.value == null) {
    error.value = '请先选择课程'
    input.value = ''
    return
  }
  uploading.value = true
  error.value = ''
  try {
    await uploadDocument({ file, courseId: courseId.value, chapterId: chapterId.value ?? undefined })
    await load()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '上传失败'
  } finally {
    uploading.value = false
    input.value = ''
  }
}

async function onDelete(doc: DocumentView) {
  if (!window.confirm(`确定删除文档「${doc.title}」吗？其分片与引用将一并清理。`)) return
  try {
    await deleteDocument(doc.id)
    await load()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '删除失败'
  }
}

onMounted(() => {
  load()
  loadCourses()
})
</script>

<template>
  <p v-if="error" class="form-error">{{ error }}</p>

  <section v-if="canManage" class="panel">
    <h2 class="panel-title">上传文档</h2>
        <div class="upload-row">
          <label class="field field-inline">
            <span class="field-label">课程</span>
            <select v-model.number="courseId" class="select" @change="onCourseChange">
              <option v-for="course in courses" :key="course.id" :value="course.id">
                {{ course.name }}（{{ course.code }}）
              </option>
            </select>
          </label>
          <label class="field field-inline">
            <span class="field-label">章节（可选）</span>
            <select v-model.number="chapterId" class="select">
              <option :value="null">不归属章节</option>
              <option v-for="chapter in chapters" :key="chapter.id" :value="chapter.id">
                {{ chapter.title }}
              </option>
            </select>
          </label>
          <button class="btn btn-primary" type="button" :disabled="uploading || courseId == null" @click="pickFile">
            {{ uploading ? '上传中…' : '选择并上传' }}
          </button>
          <input ref="fileInput" type="file" accept=".pdf,.docx,.txt" class="hidden-input" @change="onFilePicked" />
        </div>
      </section>

      <section class="panel">
        <h2 class="panel-title">文档列表（{{ total }}）</h2>
        <table class="data-table">
          <thead>
            <tr>
              <th>标题</th>
              <th>文件名</th>
              <th>类型</th>
              <th>大小</th>
              <th>状态</th>
              <th>分片</th>
              <th>上传时间</th>
              <th v-if="canManage">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="doc in records" :key="doc.id">
              <td>{{ doc.title }}</td>
              <td>{{ doc.fileName }}</td>
              <td>{{ doc.fileType ?? '—' }}</td>
              <td>{{ formatSize(doc.fileSize) }}</td>
              <td>{{ doc.status }}</td>
              <td>{{ doc.chunkCount }}</td>
              <td>{{ doc.createdAt ?? '—' }}</td>
              <td v-if="canManage">
                <button class="btn btn-ghost" type="button" @click="onDelete(doc)">删除</button>
              </td>
            </tr>
            <tr v-if="!records.length">
              <td colspan="8" class="empty">暂无文档</td>
            </tr>
          </tbody>
        </table>
      </section>
</template>

<style scoped>
.upload-row {
  display: flex;
  align-items: end;
  gap: 12px;
  flex-wrap: wrap;
}

.field-inline {
  min-width: 180px;
}

.field-inline select,
.field-inline input {
  width: 100%;
}

.select {
  height: 36px;
  padding: 0 12px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  font-size: 13px;
  font-family: var(--font-sans);
  background: var(--color-panel);
  color: var(--text-primary);
}

.hidden-input {
  display: none;
}

.empty {
  color: var(--text-faint);
  text-align: center;
  padding: 24px 0;
}
</style>
