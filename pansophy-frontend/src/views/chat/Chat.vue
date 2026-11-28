<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import {
  askQuestion,
  deleteQaSession,
  fetchQaSessionDetail,
  fetchQaSessions,
} from '@/api/qa'
import { fetchChapters, fetchCourses } from '@/api/course'
import type {
  ChapterView,
  CourseView,
  QaAnswerMode,
  QaAskResponse,
  QaSessionView,
  SourceCitation,
} from '@/api/types'

/** 本地对话消息：在历史消息视图基础上补充发送态、失败与重试上下文。 */
interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  sources: SourceCitation[]
  mode?: string
  answerMode?: QaAnswerMode | null
  usedLlm?: boolean
  failed?: boolean
  failure?: string
  retryText?: string
  createdAt?: string | null
}

const NARROW_QUERY = '(max-width: 900px)'

const courses = ref<CourseView[]>([])
const chapters = ref<ChapterView[]>([])
const sessions = ref<QaSessionView[]>([])
const messages = ref<ChatMessage[]>([])
const input = ref('')
const answerMode = ref<QaAnswerMode>('hybrid')
const temperature = ref(0.2)
const route = useRoute()

const activeSessionId = ref('')
const pendingCourseId = ref<number | null>(null)
const chapterId = ref<number | null>(null)
const sending = ref(false)
const sessionLoading = ref(false)
const loadError = ref('')
const sideOpen = ref(true)
const isNarrow = ref(false)

const scrollRef = ref<HTMLElement | null>(null)
const taRef = ref<HTMLTextAreaElement | null>(null)
const composing = ref(false)
const atBottom = ref(true)

/** 会话详情请求序号：快速切换时只认最后一次响应。 */
let sessionLoadSeq = 0
let narrowMedia: MediaQueryList | null = null

const lockedCourse = computed(() => activeSessionId.value !== '')

watch(pendingCourseId, async (id) => {
  chapters.value = []
  chapterId.value = null
  if (id == null) return
  try {
    const resp = await fetchChapters(id)
    chapters.value = resp.data
  } catch {
    chapters.value = []
  }
}, { immediate: true })

const currentTitle = computed(() => {
  const current = sessions.value.find((item) => item.sessionId === activeSessionId.value)
  return current?.title || '智能问答'
})

const scopeLabel = computed(() => courseName(pendingCourseId.value))

function courseName(id: number | null): string {
  if (id == null) return '通识问答'
  return courses.value.find((c) => c.id === id)?.name ?? '课程问答'
}

function formatTime(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const pad = (n: number) => String(n).padStart(2, '0')
  if (d.toDateString() === new Date().toDateString()) {
    return `${pad(d.getHours())}:${pad(d.getMinutes())}`
  }
  return `${d.getMonth() + 1}-${d.getDate()} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

/* -------------------------------- 会话与历史 -------------------------------- */

async function loadCourses() {
  try {
    const resp = await fetchCourses()
    courses.value = resp.data
  } catch {
    courses.value = []
  }
}

async function loadSessions() {
  try {
    const resp = await fetchQaSessions()
    sessions.value = resp.data
  } catch {
    // 列表不可用不阻断本轮对话，侧栏退化为空态。
  }
}

async function openSession(item: QaSessionView) {
  if (item.sessionId === activeSessionId.value && !loadError.value) {
    if (isNarrow.value) sideOpen.value = false
    return
  }
  const seq = ++sessionLoadSeq
  sessionLoading.value = true
  messages.value = []
  activeSessionId.value = item.sessionId
  pendingCourseId.value = item.courseId
  loadError.value = ''
  if (isNarrow.value) sideOpen.value = false

  try {
    const resp = await fetchQaSessionDetail(item.sessionId)
    if (seq !== sessionLoadSeq) return
    const detail = resp.data
    messages.value = detail.messages.map((m) => ({
      role: m.role === 'assistant' ? 'assistant' : 'user',
      content: m.content,
      sources: m.sources ?? [],
      createdAt: m.createdAt,
    }))
    pendingCourseId.value = detail.courseId
  } catch (e) {
    if (seq !== sessionLoadSeq) return
    loadError.value = e instanceof Error ? e.message : '历史消息加载失败'
    messages.value = []
  } finally {
    if (seq === sessionLoadSeq) sessionLoading.value = false
  }
  void scrollToEnd(true)
}

function startNewChat() {
  sessionLoadSeq += 1
  activeSessionId.value = ''
  messages.value = []
  input.value = ''
  loadError.value = ''
  sessionLoading.value = false
  atBottom.value = true
  void nextTick(() => {
    taRef.value?.focus()
    autosize()
  })
}

async function removeSession(item: QaSessionView) {
  if (!window.confirm(`确定删除会话「${item.title}」吗？历史消息将不再展示。`)) return
  try {
    await deleteQaSession(item.sessionId)
    if (item.sessionId === activeSessionId.value) startNewChat()
    await loadSessions()
  } catch (e) {
    loadError.value = e instanceof Error ? e.message : '删除会话失败'
  }
}

/* -------------------------------- 对话交互 -------------------------------- */

const canSend = computed(
  () => Boolean(input.value.trim()) && !sending.value && !sessionLoading.value,
)

function scrollToEnd(force = false) {
  return nextTick().then(() => {
    const element = scrollRef.value
    if (!element) return
    if (!force && !atBottom.value) return
    element.scrollTop = element.scrollHeight
  })
}

function onStreamScroll() {
  const element = scrollRef.value
  if (!element) return
  atBottom.value = element.scrollHeight - element.scrollTop - element.clientHeight < 90
}

function autosize() {
  const element = taRef.value
  if (!element) return
  element.style.height = 'auto'
  const max = 22 * 6 + 20
  element.style.height = `${Math.min(element.scrollHeight, max)}px`
  element.style.overflowY = element.scrollHeight > max ? 'auto' : 'hidden'
}

function onComposerKey(event: KeyboardEvent) {
  if (event.key !== 'Enter' || event.shiftKey) return
  // 中文输入法回车选词时不能发送：组合态与 keyCode 229 双重兜底。
  if (event.isComposing || composing.value || event.keyCode === 229) return
  event.preventDefault()
  void send()
}

function send(preset?: string) {
  const text = (preset ?? input.value).trim()
  if (!text || sending.value || sessionLoading.value) return
  loadError.value = ''
  messages.value.push({ role: 'user', content: text, sources: [] })
  input.value = ''
  atBottom.value = true
  void nextTick(autosize)
  void scrollToEnd(true)
  void requestAnswer(text)
}

async function requestAnswer(text: string) {
  sending.value = true
  messages.value.push({ role: 'assistant', content: '', sources: [], retryText: text })
  const reply = messages.value[messages.value.length - 1]
  void scrollToEnd(true)

  try {
    const resp = await askQuestion({
      question: text,
      courseId: pendingCourseId.value ?? undefined,
      chapterId: chapterId.value ?? undefined,
      sessionId: activeSessionId.value || undefined,
      mode: answerMode.value,
      temperature: temperature.value,
    })
    const data: QaAskResponse = resp.data
    reply.content = data.answer
    reply.sources = data.sources ?? []
    reply.mode = data.mode
    reply.answerMode = data.answerMode
    reply.usedLlm = data.usedLlm
    activeSessionId.value = data.sessionId
    // 首轮新建会话后刷新侧栏；续问的末条摘要由列表接口重新下发。
    void loadSessions()
  } catch (e) {
    reply.failed = true
    reply.failure = e instanceof Error ? e.message : '回答失败，请稍后重试。'
  } finally {
    sending.value = false
    void scrollToEnd()
  }
}

function retry(index: number) {
  const target = messages.value[index]
  if (!target?.retryText || sending.value) return
  messages.value.splice(index, 1)
  void requestAnswer(target.retryText)
}

/** 未引入 Markdown 渲染位点，去除模型残留的加粗标记，避免露出星号。 */
function cleanText(content: string): string {
  return content.replace(/\*\*(.+?)\*\*/g, '$1').replace(/\*\*/g, '')
}

function displayText(message: ChatMessage): string {
  return message.role === 'assistant' ? cleanText(message.content) : message.content
}

/** 链路状态标注：不可用 / 降级 / 依据不足，均如实呈现，不伪装成功。 */
function modeTag(message: ChatMessage): { label: string; kind: 'down' | 'unknown' | 'mute' } | null {
  if (message.failed) return null
  if (message.mode === 'UNAVAILABLE') return { label: '服务暂不可用', kind: 'down' }
  if (message.mode === 'DEGRADED') return { label: '图谱降级·纯文本检索', kind: 'unknown' }
  if (message.usedLlm === false && message.sources.length === 0) {
    return { label: '未检索到足够课程依据', kind: 'mute' }
  }
  return null
}

const SUGGESTIONS = [
  '本课程的核心知识点有哪些？',
  '这个概念可以举例说明吗？',
  '帮我对比一下相关原理或协议',
  '这个知识点的前置知识是什么？',
]

/* -------------------------------- 窄屏侧栏 -------------------------------- */

function syncNarrow(event?: MediaQueryList | MediaQueryListEvent) {
  const narrow = event ? event.matches : Boolean(narrowMedia?.matches)
  isNarrow.value = narrow
  sideOpen.value = !narrow
}

/* -------------------------------- 生命周期 -------------------------------- */

onMounted(() => {
  loadCourses()
  loadSessions()
  syncNarrow()
  narrowMedia = typeof window.matchMedia === 'function' ? window.matchMedia(NARROW_QUERY) : null
  narrowMedia?.addEventListener('change', syncNarrow)
  // VZ-5：从图谱节点跳转时，按知识点名预填问题输入框（不自动发送，由用户确认）。
  const topic = typeof route.query.topic === 'string' ? route.query.topic.trim() : ''
  if (topic) input.value = `关于「${topic}」，请结合课程资料说明它的概念、前置知识与相关联系。`
  void nextTick(autosize)
})

onBeforeUnmount(() => {
  narrowMedia?.removeEventListener('change', syncNarrow)
})
</script>

<template>
  <section class="chat-shell">
    <aside class="chat-side" :class="{ 'is-open': sideOpen }">
      <div class="side-inner">
        <div class="side-top">
          <button class="btn btn-ghost side-new" type="button" @click="startNewChat">
            ＋ 新对话
          </button>
        </div>
        <div class="side-scroll">
          <p v-if="!sessions.length" class="side-empty">暂无历史对话</p>
          <button
            v-for="item in sessions"
            :key="item.sessionId"
            class="side-item"
            :class="{ 'is-active': item.sessionId === activeSessionId }"
            type="button"
            @click="openSession(item)"
          >
            <span class="side-title">{{ item.title }}</span>
            <span class="side-meta">{{ item.lastMessage || '（无消息）' }}</span>
            <span class="side-foot">
              <span class="side-scope">{{ courseName(item.courseId) }}</span>
              <span class="side-actions">
                <time>{{ formatTime(item.updatedAt) }}</time>
                <button
                  class="side-delete"
                  type="button"
                  aria-label="删除会话"
                  @click.stop="removeSession(item)"
                >
                  删除
                </button>
              </span>
            </span>
          </button>
        </div>
      </div>
    </aside>
    <div v-if="isNarrow && sideOpen" class="side-scrim" @click="sideOpen = false"></div>

    <div class="chat-main">
      <header class="chat-top">
        <button
          v-if="isNarrow"
          class="btn btn-ghost top-history"
          type="button"
          aria-label="展开对话历史"
          @click="sideOpen = !sideOpen"
        >
          历史
        </button>
        <div class="top-title">
          <b>{{ currentTitle }}</b>
          <small>{{ scopeLabel }}</small>
        </div>
        <label class="scope-field">
          <span class="field-label">问答范围</span>
          <select v-model.number="pendingCourseId" class="scope-select" :disabled="lockedCourse">
            <option :value="null">通识问答（不限定课程）</option>
            <option v-for="course in courses" :key="course.id" :value="course.id">
              {{ course.name }}（{{ course.code }}）
            </option>
          </select>
        </label>
      </header>

      <div ref="scrollRef" class="chat-stream" @scroll="onStreamScroll">
        <p v-if="loadError" class="form-error stream-error">{{ loadError }}</p>

        <div v-if="sessionLoading" class="stream-loading">
          <span>正在加载对话…</span>
        </div>

        <div v-if="!messages.length && !sending && !sessionLoading" class="welcome">
          <h2>你好，我是 AI 学习助教</h2>
          <p>可以就课程概念、原理辨析、知识点前置关系向我提问；回答基于课程资料生成并附溯源依据。</p>
          <div class="suggest">
            <button
              v-for="suggestion in SUGGESTIONS"
              :key="suggestion"
              class="suggest-item"
              type="button"
              @click="send(suggestion)"
            >
              {{ suggestion }}
            </button>
          </div>
        </div>

        <div v-else class="stream-inner">
          <article v-for="(msg, index) in messages" :key="index" :class="['turn', `turn-${msg.role}`]">
            <div class="turn-avatar" :class="msg.role === 'assistant' ? 'avatar-ai' : 'avatar-user'">
              {{ msg.role === 'assistant' ? 'AI' : '我' }}
            </div>
            <div class="turn-body">
              <p v-if="msg.content" class="turn-text">{{ displayText(msg) }}</p>
              <div v-if="msg.failed" class="turn-fail">
                <span>{{ msg.failure || '回答失败，请稍后重试。' }}</span>
                <button class="btn btn-ghost mini-btn" type="button" @click="retry(index)">重试</button>
              </div>

              <span
                v-if="modeTag(msg)"
                class="badge"
                :class="modeTag(msg)!.kind === 'down' ? 'badge-down' : 'badge-unknown'"
              >
                {{ modeTag(msg)!.label }}
              </span>

              <details v-if="msg.sources?.length" class="src">
                <summary>参考了 {{ msg.sources.length }} 份资料</summary>
                <ul>
                  <li v-for="(source, sIndex) in msg.sources" :key="sIndex">
                    <b>{{ source.doc || `资料 ${sIndex + 1}` }}</b>
                    <p v-if="source.section" class="src-line">章节：{{ source.section }}</p>
                    <p v-if="source.chunk" class="src-line">片段：{{ source.chunk }}</p>
                    <p v-if="source.evidence" class="src-evidence">“{{ source.evidence }}”</p>
                  </li>
                </ul>
              </details>
            </div>
          </article>
        </div>
      </div>

      <div class="composer">
        <div class="composer-box">
          <textarea
            ref="taRef"
            v-model="input"
            class="composer-input"
            rows="1"
            maxlength="2000"
            placeholder="问我关于课程内容的问题…（Enter 发送，Shift+Enter 换行）"
            @input="autosize"
            @keydown="onComposerKey"
            @compositionstart="composing = true"
            @compositionend="composing = false"
          ></textarea>
          <button class="btn btn-primary composer-send" type="button" :disabled="!canSend" @click="send()">
            {{ sending ? '回答中…' : '发送' }}
          </button>
        </div>
        <div class="composer-meta">
          <label v-if="!lockedCourse && chapters.length" class="composer-mode">
            章节范围
            <select v-model="chapterId">
              <option :value="null">全部章节</option>
              <option v-for="chapter in chapters" :key="chapter.id" :value="chapter.id">
                {{ chapter.title }}
              </option>
            </select>
          </label>
          <label class="composer-mode">
            问答模式
            <select v-model="answerMode">
              <option value="hybrid">混合检索 + 图谱</option>
              <option value="vector">仅向量检索</option>
              <option value="graph">仅知识图谱</option>
              <option value="llm">仅大模型</option>
            </select>
          </label>
          <label class="composer-mode composer-temperature">
            温度
            <input v-model.number="temperature" type="range" min="0" max="1" step="0.1" />
            <span>{{ temperature.toFixed(1) }}</span>
          </label>
          <p class="composer-note">回答基于课程知识库与图谱检索生成；未检索到依据时不会脱离课程范围自由发挥，重要结论请以课程资料为准。</p>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.chat-shell {
  display: flex;
  flex: 1;
  min-height: 0;
  height: calc(100dvh - 176px);
  min-height: 440px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: var(--color-panel);
  overflow: hidden;
}

/* 侧栏 */
.chat-side {
  flex: none;
  width: 252px;
  border-right: 1px solid var(--color-border);
  background: var(--color-panel);
  overflow: hidden;
}

.side-inner {
  width: 252px;
  height: 100%;
  display: flex;
  flex-direction: column;
}

.side-top {
  flex: none;
  padding: 12px 10px 8px;
}

.side-new {
  width: 100%;
}

.side-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 4px 8px 12px;
}

.side-empty {
  margin: 18px 10px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--text-faint);
}

.side-item {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 9px 10px;
  border: 0;
  border-radius: var(--radius);
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.side-item:hover {
  background: var(--color-panel-hover);
}

.side-item.is-active {
  background: var(--color-panel-hover);
  box-shadow: inset 0 0 0 1px var(--color-border);
}

.side-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.side-meta {
  font-size: 11.5px;
  color: var(--text-muted);
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.side-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 10.5px;
  color: var(--text-faint);
}

.side-scope {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.side-actions {
  flex: none;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.side-foot time {
  font-variant-numeric: tabular-nums;
}

.side-delete {
  border: 0;
  background: transparent;
  padding: 0;
  font-size: 10.5px;
  color: var(--text-faint);
  cursor: pointer;
}

.side-delete:hover {
  color: var(--color-red);
}

.side-scrim {
  position: fixed;
  inset: 0;
  z-index: 10;
  background: rgba(0, 0, 0, 0.34);
}

/* 主区 */
.chat-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.chat-top {
  flex: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--color-border);
}

.top-title {
  min-width: 0;
  display: flex;
  flex-direction: column;
  line-height: 1.3;
}

.top-title b {
  font-size: 14px;
  font-weight: 600;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.top-title small {
  font-size: 11px;
  color: var(--text-muted);
}

.scope-field {
  flex: none;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.scope-select {
  height: 32px;
  padding: 0 10px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  font-size: 12.5px;
  font-family: var(--font-sans);
  background: var(--color-panel);
  color: var(--text-primary);
}

.scope-select:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

/* 消息流 */
.chat-stream {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 18px 20px 8px;
}

.stream-error {
  max-width: 760px;
  margin: 0 auto 14px;
}

.stream-loading {
  max-width: 800px;
  margin: 6vh auto 0;
  text-align: center;
  font-size: 12.5px;
  color: var(--text-muted);
}

.welcome {
  max-width: 640px;
  margin: 8vh auto 0;
  padding: 0 4px;
  text-align: center;
}

.welcome h2 {
  margin: 0 0 8px;
  font-size: 19px;
  font-weight: 600;
}

.welcome p {
  margin: 0 0 22px;
  font-size: 13px;
  line-height: 1.75;
  color: var(--text-muted);
}

.suggest {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.suggest-item {
  padding: 11px 13px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: var(--color-panel);
  color: var(--text-ghost);
  font-size: 12.5px;
  line-height: 1.5;
  text-align: left;
  cursor: pointer;
}

.suggest-item:hover {
  background: var(--color-panel-hover);
  color: var(--text-primary);
}

.stream-inner {
  max-width: 800px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.turn {
  display: flex;
  gap: 9px;
  max-width: 100%;
}

.turn-user {
  justify-content: flex-end;
}

.turn-avatar {
  flex: none;
  width: 32px;
  height: 32px;
  margin-top: 1px;
  display: grid;
  place-items: center;
  border: 1px solid var(--color-border);
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
}

.avatar-ai {
  color: var(--color-indigo);
  background: var(--color-panel);
}

.avatar-user {
  background: var(--color-panel-hover);
}

.turn-body {
  min-width: 0;
  max-width: 76%;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.turn-user .turn-body {
  align-items: flex-end;
}

.turn-text {
  margin: 0;
  font-size: 14px;
  line-height: 1.7;
  color: var(--text-primary);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.turn-user .turn-text {
  padding: 9px 14px;
  border-radius: var(--radius) var(--radius) var(--radius) 4px;
  background: var(--color-panel-hover);
}

.turn-fail {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: var(--color-panel);
  font-size: 12px;
  color: var(--text-muted);
}

.mini-btn {
  height: 24px;
  padding: 0 10px;
  font-size: 11.5px;
}

/* 溯源 */
.src {
  font-size: 11.5px;
  color: var(--text-muted);
}

.src summary {
  width: fit-content;
  padding: 3px 9px;
  border: 1px solid var(--color-border);
  border-radius: 999px;
  background: var(--color-panel);
  color: var(--text-ghost);
  cursor: pointer;
  list-style: none;
}

.src[open] summary {
  margin-bottom: 8px;
}

.src ul {
  margin: 0;
  padding: 0 0 0 2px;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.src li {
  padding: 8px 11px;
  border-left: 2px solid var(--color-border);
  border-radius: 0 var(--radius) var(--radius) 0;
  background: var(--color-panel);
}

.src li b {
  display: block;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--text-ghost);
}

.src-line {
  margin: 3px 0 0;
  font-size: 11px;
  color: var(--text-muted);
}

.src-evidence {
  margin: 3px 0 0;
  font-size: 11px;
  line-height: 1.65;
  color: var(--text-faint);
  overflow-wrap: anywhere;
}

/* 输入区 */
.composer {
  flex: none;
  padding: 10px 20px 12px;
}

.composer-box {
  max-width: 800px;
  margin: 0 auto;
  display: flex;
  align-items: flex-end;
  gap: 8px;
  padding: 8px 8px 8px 14px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: var(--color-panel);
}

.composer-box:focus-within {
  border-color: rgba(94, 106, 210, 0.5);
}

.composer-input {
  flex: 1;
  min-width: 0;
  max-height: 152px;
  padding: 8px 0;
  border: 0;
  background: transparent;
  color: var(--text-primary);
  font: inherit;
  font-size: 14px;
  line-height: 22px;
  resize: none;
  outline: none;
  overflow-y: hidden;
}

.composer-input::placeholder {
  color: var(--text-faint);
}

.composer-send {
  flex: none;
}

.composer-meta {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  margin-top: 7px;
  flex-wrap: wrap;
}

.composer-mode {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11px;
  color: var(--text-muted);
}

.composer-mode select {
  height: 26px;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  background: var(--color-panel);
  color: var(--text-muted);
  font-size: 11px;
  padding: 0 6px;
}

.composer-temperature input[type='range'] {
  width: 72px;
  accent-color: var(--accent);
}

.composer-note {
  max-width: 800px;
  margin: 0;
  text-align: center;
  font-size: 10.5px;
  line-height: 1.5;
  color: var(--text-faint);
}

/* 窄屏：侧栏抽屉 */
@media (max-width: 900px) {
  .chat-side {
    position: fixed;
    top: 0;
    bottom: 0;
    left: 0;
    z-index: 20;
    width: 272px;
    transform: translateX(-100%);
    transition: transform 150ms ease;
  }

  .chat-side.is-open {
    transform: translateX(0);
  }

  .side-inner {
    width: 272px;
  }

  .chat-stream {
    padding: 16px 14px 8px;
  }

  .composer {
    padding: 8px 14px 10px;
  }

  .suggest {
    grid-template-columns: minmax(0, 1fr);
  }

  .turn-body {
    max-width: 86%;
  }
}
</style>
