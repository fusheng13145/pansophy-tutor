<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import {
  abortUploadSession,
  completeUploadSession,
  createUploadSession,
  deleteDocument,
  fetchDocumentKnowledgePoints,
  fetchDocumentVersions,
  fetchDocuments,
  fetchUploadSessions,
  replaceDocument,
  updateDocument,
  uploadDocument,
  uploadDocumentChunk,
} from '@/api/kb'
import { fetchCourses, fetchChapters } from '@/api/course'
import type {
  ChapterView,
  CourseView,
  DocumentVersionView,
  DocumentView,
  KgNodeView,
  UploadSessionView,
} from '@/api/types'
import Modal from '@/components/Modal.vue'
import { formatSize, totalPages as calcTotalPages } from '@/utils/format'

const PAGE_SIZE = 20
const CHUNK_THRESHOLD = 20 * 1024 * 1024
const CHUNK_SIZE = 5 * 1024 * 1024

const userStore = useUserStore()
const route = useRoute()
const router = useRouter()
const canManage = computed(() => ['ADMIN', 'TEACHER'].includes(userStore.role))

const records = ref<DocumentView[]>([])
const total = ref(0)
const page = ref(1)
const error = ref('')
const keyword = ref('')
const uploading = ref(false)
const uploadPercent = ref(0)
const uploadMessage = ref('')
const activeSessions = ref<UploadSessionView[]>([])
const resumeTarget = ref<UploadSessionView | null>(null)

const fileInput = ref<HTMLInputElement | null>(null)
const replaceInput = ref<HTMLInputElement | null>(null)
const courses = ref<CourseView[]>([])
const chapters = ref<ChapterView[]>([])
const courseId = ref<number | null>(null)
const chapterId = ref<number | null>(null)

/** 编辑弹窗 */
const editing = ref<DocumentView | null>(null)
const editTitle = ref('')
const editChapterId = ref<number | null>(null)
const savingEdit = ref(false)

/** 版本历史弹窗 */
const versionDoc = ref<DocumentView | null>(null)
const versions = ref<DocumentVersionView[]>([])
const loadingVersions = ref(false)

/** 文档反向关联的知识点（T6.13） */
const knowledgeDoc = ref<DocumentView | null>(null)
const knowledgeNodes = ref<KgNodeView[]>([])
const loadingKnowledge = ref(false)

/** 替换内容待处理文档 */
const replaceTarget = ref<DocumentView | null>(null)
const replacing = ref(false)

const totalPages = computed(() => calcTotalPages(total.value, PAGE_SIZE))

async function load() {
  error.value = ''
  try {
    const resp = await fetchDocuments({
      courseId: courseId.value ?? undefined,
      chapterId: chapterId.value ?? undefined,
      keyword: keyword.value || undefined,
      page: page.value,
      size: PAGE_SIZE,
    })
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
      await loadUploadSessions()
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : '加载课程失败'
  }
}

async function loadUploadSessions() {
  if (!canManage.value || courseId.value == null) {
    activeSessions.value = []
    return
  }
  try {
    activeSessions.value = (await fetchUploadSessions({
      courseId: courseId.value,
      status: 'UPLOADING',
    })).data
  } catch {
    activeSessions.value = []
  }
}

function onCourseChange() {
  void loadChapters(courseId.value!).then(() => {
    page.value = 1
    void load()
    void loadUploadSessions()
  })
}

function onFilterChange() {
  page.value = 1
  void load()
}

function pickUploadFile() {
  fileInput.value?.click()
}

async function onUploadPicked(event: Event) {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  if (files.length === 0) return
  if (courseId.value == null) {
    error.value = '请先选择课程'
    input.value = ''
    return
  }

  const resume = resumeTarget.value
  resumeTarget.value = null
  if (resume != null && (files[0].name !== resume.fileName || files[0].size !== resume.fileSize)) {
    error.value = '续传需选择同一文件（文件名与大小一致）'
    input.value = ''
    return
  }

  uploading.value = true
  error.value = ''
  uploadMessage.value = ''
  uploadPercent.value = resume?.percent ?? 0
  try {
    const queue = resume != null ? [files[0]] : files
    for (let index = 0; index < queue.length; index++) {
      const file = queue[index]
      if (queue.length > 1) {
        uploadMessage.value = `正在上传 ${index + 1} / ${queue.length}：${file.name}`
      }
      if (resume != null || file.size > CHUNK_THRESHOLD) {
        await runChunkedUpload(file, resume)
      } else {
        await uploadDocument({ file, courseId: courseId.value, chapterId: chapterId.value ?? undefined })
      }
    }
    uploadMessage.value = queue.length > 1
      ? `已上传 ${queue.length} 个文件，均进入解析`
      : '上传成功，已进入解析'
    page.value = 1
    await load()
    await loadUploadSessions()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '上传失败'
    await loadUploadSessions()
  } finally {
    uploading.value = false
    input.value = ''
  }
}

async function runChunkedUpload(file: File, existing: UploadSessionView | null) {
  let session = existing
  if (session == null) {
    const resp = await createUploadSession({
      fileName: file.name,
      fileSize: file.size,
      courseId: courseId.value!,
      chapterId: chapterId.value ?? undefined,
      chunkSize: CHUNK_SIZE,
    })
    session = resp.data
  }

  const uploaded = new Set(session.uploadedIndexes)
  for (let index = 0; index < session.totalChunks; index++) {
    if (uploaded.has(index)) continue
    const start = index * session.chunkSize
    const chunk = file.slice(start, Math.min(file.size, start + session.chunkSize))
    session = (await uploadDocumentChunk(session.id, index, chunk)).data
    uploadPercent.value = session.percent
    uploadMessage.value = `已上传 ${session.uploadedChunks} / ${session.totalChunks} 片`
  }

  const completed = (await completeUploadSession(session.id)).data
  uploadPercent.value = 100
  uploadMessage.value = completed.documentId != null
    ? '分片合并成功，已进入解析'
    : '分片合并完成'
}

function resumeUpload(session: UploadSessionView) {
  if (uploading.value) return
  resumeTarget.value = session
  fileInput.value?.click()
}

async function cancelUpload(session: UploadSessionView) {
  if (!window.confirm(`确定取消「${session.fileName}」的未完成上传吗？`)) return
  try {
    await abortUploadSession(session.id)
    await loadUploadSessions()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '取消失败'
  }
}

function openEdit(doc: DocumentView) {
  editing.value = doc
  editTitle.value = doc.title
  editChapterId.value = doc.chapterId
}

async function saveEdit() {
  if (editing.value == null) return
  savingEdit.value = true
  error.value = ''
  try {
    await updateDocument(editing.value.id, {
      title: editTitle.value.trim() || editing.value.title,
      chapterId: editChapterId.value,
    })
    editing.value = null
    await load()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '保存失败'
  } finally {
    savingEdit.value = false
  }
}

function pickReplaceFile(doc: DocumentView) {
  replaceTarget.value = doc
  replaceInput.value?.click()
}

async function onReplacePicked(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file || replaceTarget.value == null) {
    input.value = ''
    return
  }
  replacing.value = true
  error.value = ''
  try {
    await replaceDocument(replaceTarget.value.id, file)
    replaceTarget.value = null
    await load()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '替换失败'
  } finally {
    replacing.value = false
    input.value = ''
  }
}

async function openVersions(doc: DocumentView) {
  versionDoc.value = doc
  versions.value = []
  loadingVersions.value = true
  try {
    const resp = await fetchDocumentVersions(doc.id)
    versions.value = resp.data
  } catch (e) {
    error.value = e instanceof Error ? e.message : '版本历史加载失败'
  } finally {
    loadingVersions.value = false
  }
}

async function openKnowledge(doc: DocumentView) {
  knowledgeDoc.value = doc
  knowledgeNodes.value = []
  loadingKnowledge.value = true
  try {
    const resp = await fetchDocumentKnowledgePoints(doc.id)
    knowledgeNodes.value = resp.data
  } catch (e) {
    error.value = e instanceof Error ? e.message : '关联知识点加载失败'
  } finally {
    loadingKnowledge.value = false
  }
}

function openGraphForNode(doc: DocumentView, nodeName: string) {
  void router.push({ name: 'graph', query: { courseId: String(doc.courseId), topic: nodeName } })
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

function prevPage() {
  if (page.value > 1) {
    page.value--
    void load()
  }
}

function nextPage() {
  if (page.value < totalPages.value) {
    page.value++
    void load()
  }
}

onMounted(() => {
  const keywordFromRoute = route.query.keyword
  if (typeof keywordFromRoute === 'string') keyword.value = keywordFromRoute
  void loadCourses().then(() => load())
})
</script>

<template>
  <p v-if="error" class="form-error">{{ error }}</p>

  <!-- 筛选 -->
  <section class="panel">
    <div class="filter-row">
      <label class="field field-inline">
        <span class="field-label">课程</span>
        <select v-model.number="courseId" class="select" @change="onCourseChange">
          <option :value="null">全部课程</option>
          <option v-for="course in courses" :key="course.id" :value="course.id">
            {{ course.name }}（{{ course.code }}）
          </option>
        </select>
      </label>
      <label class="field field-inline">
        <span class="field-label">章节</span>
        <select v-model.number="chapterId" class="select" @change="onFilterChange">
          <option :value="null">全部章节</option>
          <option v-for="chapter in chapters" :key="chapter.id" :value="chapter.id">
            {{ chapter.title }}
          </option>
        </select>
      </label>
      <label class="field field-inline keyword-field">
        <span class="field-label">关键词</span>
        <input v-model="keyword" class="select" type="text" placeholder="标题 / 文件名" @keyup.enter="onFilterChange" />
      </label>
      <button class="btn btn-ghost" type="button" @click="onFilterChange">搜索</button>
    </div>
  </section>

  <!-- 上传 -->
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
      <button class="btn btn-primary" type="button" :disabled="uploading || courseId == null" @click="pickUploadFile">
        {{ uploading ? '上传中…' : '选择并上传' }}
      </button>
      <input ref="fileInput" type="file" accept=".pdf,.docx,.txt" multiple class="hidden-input" @change="onUploadPicked" />
      <input ref="replaceInput" type="file" accept=".pdf,.docx,.txt" class="hidden-input" @change="onReplacePicked" />
    </div>
    <div v-if="uploading" class="upload-progress">
      <div class="upload-progress-bar"><span :style="{ width: `${uploadPercent}%` }"></span></div>
      <span class="upload-progress-text">{{ uploadPercent }}% · {{ uploadMessage || '上传中…' }}</span>
    </div>
    <p v-if="!uploading && uploadMessage" class="upload-hint">{{ uploadMessage }}</p>
    <p class="upload-hint">
      支持 PDF / DOCX / TXT，单文件 ≤ 20MB；超过 20MB 自动走分片上传（合并上限 200MB）。文件名会被净化保存。
    </p>

    <div v-if="activeSessions.length" class="resume-box">
      <div v-for="session in activeSessions" :key="session.id" class="resume-row">
        <span class="resume-name">{{ session.fileName }}（{{ session.percent }}%，{{ session.uploadedChunks }}/{{ session.totalChunks }} 片）</span>
        <button class="btn btn-ghost mini" type="button" :disabled="uploading" @click="resumeUpload(session)">继续上传</button>
        <button class="btn btn-ghost mini" type="button" :disabled="uploading" @click="cancelUpload(session)">取消</button>
      </div>
    </div>
  </section>

  <!-- 列表 -->
  <section class="panel">
    <h2 class="panel-title">文档列表（{{ total }}）</h2>
    <table class="data-table">
      <thead>
        <tr>
          <th>标题</th>
          <th>文件名</th>
          <th>类型</th>
          <th>大小</th>
          <th>版本</th>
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
          <td>v{{ doc.version }}</td>
          <td>{{ doc.status }}</td>
          <td>{{ doc.chunkCount }}</td>
          <td>{{ doc.createdAt ?? '—' }}</td>
          <td v-if="canManage" class="cell-actions">
            <button class="btn btn-ghost mini" type="button" @click="openEdit(doc)">编辑</button>
            <button class="btn btn-ghost mini" type="button" :disabled="replacing" @click="pickReplaceFile(doc)">替换</button>
            <button class="btn btn-ghost mini" type="button" @click="openVersions(doc)">版本</button>
            <button class="btn btn-ghost mini" type="button" @click="openKnowledge(doc)">知识点</button>
            <button class="btn btn-ghost mini" type="button" @click="onDelete(doc)">删除</button>
          </td>
        </tr>
        <tr v-if="!records.length">
          <td :colspan="canManage ? 9 : 8" class="empty">暂无文档</td>
        </tr>
      </tbody>
    </table>
    <div class="pager">
      <button class="btn btn-ghost mini" type="button" :disabled="page <= 1" @click="prevPage">上一页</button>
      <span>第 {{ page }} / {{ totalPages }} 页 · 共 {{ total }} 条</span>
      <button class="btn btn-ghost mini" type="button" :disabled="page >= totalPages" @click="nextPage">下一页</button>
    </div>
  </section>

  <!-- 编辑弹窗 -->
  <Modal :open="editing != null" title="编辑文档" width="520px" @update:open="editing = null">
    <div class="form-col">
      <label class="field">
        <span class="field-label">标题</span>
        <input v-model="editTitle" class="select" type="text" />
      </label>
      <label class="field">
        <span class="field-label">归属章节</span>
        <select v-model.number="editChapterId" class="select">
          <option :value="null">不归属章节</option>
          <option v-for="chapter in chapters" :key="chapter.id" :value="chapter.id">
            {{ chapter.title }}
          </option>
        </select>
      </label>
    </div>
    <template #footer>
      <button class="btn btn-ghost" type="button" @click="editing = null">取消</button>
      <button class="btn btn-primary" type="button" :disabled="savingEdit" @click="saveEdit">保存</button>
    </template>
  </Modal>

  <!-- 版本历史弹窗 -->
  <Modal :open="versionDoc != null" title="版本历史" width="600px" @update:open="versionDoc = null">
    <table class="data-table">
      <thead>
        <tr>
          <th>版本</th>
          <th>文件名</th>
          <th>大小</th>
          <th>上传人</th>
          <th>状态</th>
          <th>上传时间</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="version in versions" :key="version.id">
          <td>v{{ version.version }}</td>
          <td>{{ version.fileName }}</td>
          <td>{{ formatSize(version.fileSize) }}</td>
          <td>{{ version.uploaderId != null ? `#${version.uploaderId}` : '—' }}</td>
          <td>
            <span :class="version.active ? 'badge badge-up' : 'badge badge-unknown'">
              {{ version.active ? '当前' : '历史' }}
            </span>
          </td>
          <td>{{ version.createdAt ?? '—' }}</td>
        </tr>
        <tr v-if="!loadingVersions && !versions.length">
          <td colspan="6" class="empty">暂无版本记录</td>
        </tr>
      </tbody>
    </table>
  </Modal>

  <!-- 关联知识点弹窗（T6.13） -->
  <Modal
    :open="knowledgeDoc != null"
    :title="`关联知识点 · ${knowledgeDoc?.title ?? ''}`"
    width="640px"
    @update:open="knowledgeDoc = null"
  >
    <p class="knowledge-hint">
      以下知识点在抽取时以「{{ knowledgeDoc?.fileName }}」为来源文档，可跳转到图谱定位。
    </p>
    <ul v-if="knowledgeNodes.length" class="knowledge-list">
      <li v-for="node in knowledgeNodes" :key="node.name" class="knowledge-item">
        <div class="knowledge-main">
          <b>{{ node.name }}</b>
          <span v-if="node.chapter" class="badge badge-unknown">{{ node.chapter }}</span>
          <p v-if="node.definition" class="knowledge-def">{{ node.definition }}</p>
          <p v-if="node.provenance?.section" class="knowledge-source">
            来源片段：{{ node.provenance.section }}
          </p>
        </div>
        <button
          class="btn btn-ghost mini"
          type="button"
          @click="knowledgeDoc && openGraphForNode(knowledgeDoc, node.name)"
        >
          在图谱中查看
        </button>
      </li>
    </ul>
    <p v-else-if="!loadingKnowledge" class="empty">该文档暂未抽取到关联知识点。</p>
    <p v-else class="empty">加载中…</p>
  </Modal>
</template>

<style scoped>
.filter-row,
.upload-row {
  display: flex;
  align-items: end;
  gap: 12px;
  flex-wrap: wrap;
}

.field-inline {
  min-width: 180px;
}

.field-inline .select {
  width: 100%;
}

.keyword-field {
  flex: 1;
  min-width: 180px;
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

.upload-progress {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 14px;
}

.upload-progress-bar {
  flex: 1;
  height: 6px;
  border-radius: 3px;
  background: var(--color-panel-hover);
  overflow: hidden;
}

.upload-progress-bar span {
  display: block;
  height: 100%;
  background: var(--color-indigo);
  transition: width 0.2s ease;
}

.upload-progress-text {
  min-width: 150px;
  font-size: 12px;
  color: var(--text-muted);
}

.upload-hint {
  margin-top: 12px;
  font-size: 12px;
  color: var(--text-muted);
}

.resume-box {
  margin-top: 14px;
  padding: 10px 12px;
  border: 1px dashed var(--color-border);
  border-radius: 8px;
}

.resume-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.resume-name {
  flex: 1;
  min-width: 220px;
  font-size: 13px;
}

.cell-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.mini {
  height: 28px;
  padding: 0 10px;
  font-size: 12px;
}

.pager {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: var(--spacing-12);
  font-size: 12px;
  color: var(--text-muted);
}

.form-col {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-16);
}

.empty {
  color: var(--text-faint);
  text-align: center;
  padding: 24px 0;
}

.knowledge-hint {
  margin: 0 0 var(--spacing-12);
  font-size: 12px;
  color: var(--text-muted);
  line-height: 1.7;
}

.knowledge-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.knowledge-item {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: var(--spacing-12);
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  padding: 10px 12px;
}

.knowledge-main {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.knowledge-main b {
  font-size: 13px;
}

.knowledge-def {
  margin: 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--text-ghost);
}

.knowledge-source {
  margin: 0;
  font-size: 11.5px;
  color: var(--text-faint);
}
</style>
