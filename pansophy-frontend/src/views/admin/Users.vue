<script setup lang="ts">
import { onMounted, ref } from 'vue'
import {
  createUser,
  fetchUsers,
  resetUserPassword,
  updateUser,
} from '@/api/users'
import type { UserView } from '@/api/types'

const ROLE_OPTIONS = [
  { value: 'ADMIN', label: '管理员' },
  { value: 'TEACHER', label: '教师' },
  { value: 'STUDENT', label: '学生' },
]

const STATUS_OPTIONS = [
  { value: 'ACTIVE', label: '启用' },
  { value: 'DISABLED', label: '停用' },
]

const records = ref<UserView[]>([])
const error = ref('')
const submitting = ref(false)
const editingId = ref<number | null>(null)

const username = ref('')
const password = ref('')
const nickname = ref('')
const role = ref('STUDENT')
const status = ref('ACTIVE')

function roleLabel(value: string | null): string {
  return ROLE_OPTIONS.find((o) => o.value === value)?.label ?? value ?? '—'
}

function resetForm() {
  editingId.value = null
  username.value = ''
  password.value = ''
  nickname.value = ''
  role.value = 'STUDENT'
  status.value = 'ACTIVE'
}

async function load() {
  error.value = ''
  try {
    records.value = (await fetchUsers()).data
  } catch (e) {
    error.value = e instanceof Error ? e.message : '加载用户失败'
  }
}

function startEdit(user: UserView) {
  editingId.value = user.id
  username.value = user.username
  password.value = ''
  nickname.value = user.nickname ?? ''
  role.value = user.role
  status.value = user.status
}

async function onSubmit() {
  error.value = ''
  submitting.value = true
  try {
    if (editingId.value != null) {
      await updateUser(editingId.value, {
        nickname: nickname.value.trim() || undefined,
        role: role.value,
        status: status.value,
      })
    } else {
      if (!username.value.trim() || !password.value) {
        error.value = '账号与初始密码不能为空'
        return
      }
      await createUser({
        username: username.value.trim(),
        password: password.value,
        nickname: nickname.value.trim() || undefined,
        role: role.value,
      })
    }
    resetForm()
    await load()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '保存失败'
  } finally {
    submitting.value = false
  }
}

async function onResetPassword(user: UserView) {
  const next = window.prompt(`为账号「${user.username}」设置新密码：`)
  if (next == null) return
  if (!next) {
    error.value = '新密码不能为空'
    return
  }
  error.value = ''
  try {
    await resetUserPassword(user.id, next)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '重置密码失败'
  }
}

async function onToggleStatus(user: UserView) {
  const nextStatus = user.status === 'ACTIVE' ? 'DISABLED' : 'ACTIVE'
  error.value = ''
  try {
    await updateUser(user.id, { status: nextStatus })
    await load()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '更新状态失败'
  }
}

onMounted(load)
</script>

<template>
  <section class="panel">
    <h2 class="panel-title">{{ editingId != null ? '编辑用户' : '新建用户' }}</h2>
    <p v-if="error" class="form-error">{{ error }}</p>

    <form class="user-form" @submit.prevent="onSubmit">
      <label class="field field-inline">
        <span class="field-label">账号</span>
        <input v-model="username" type="text" :disabled="editingId != null" placeholder="登录账号" />
      </label>
      <label class="field field-inline">
        <span class="field-label">{{ editingId != null ? '新密码（留空不改）' : '初始密码' }}</span>
        <input v-model="password" type="password" autocomplete="new-password" placeholder="密码" />
      </label>
      <label class="field field-inline">
        <span class="field-label">昵称</span>
        <input v-model="nickname" type="text" placeholder="可选" />
      </label>
      <label class="field field-inline">
        <span class="field-label">角色</span>
        <select v-model="role" class="select">
          <option v-for="opt in ROLE_OPTIONS" :key="opt.value" :value="opt.value">
            {{ opt.label }}
          </option>
        </select>
      </label>
      <label v-if="editingId != null" class="field field-inline">
        <span class="field-label">状态</span>
        <select v-model="status" class="select">
          <option v-for="opt in STATUS_OPTIONS" :key="opt.value" :value="opt.value">
            {{ opt.label }}
          </option>
        </select>
      </label>
      <div class="form-actions">
        <button class="btn btn-primary" type="submit" :disabled="submitting">
          {{ submitting ? '保存中…' : editingId != null ? '保存修改' : '创建用户' }}
        </button>
        <button v-if="editingId != null" class="btn btn-ghost" type="button" @click="resetForm">
          取消编辑
        </button>
      </div>
    </form>
  </section>

  <section class="panel">
    <h2 class="panel-title">用户列表（{{ records.length }}）</h2>
    <table class="data-table">
      <thead>
        <tr>
          <th>账号</th>
          <th>昵称</th>
          <th>角色</th>
          <th>状态</th>
          <th>最近登录</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="user in records" :key="user.id">
          <td>{{ user.username }}</td>
          <td>{{ user.nickname ?? '—' }}</td>
          <td>{{ roleLabel(user.role) }}</td>
          <td>
            <span class="badge" :class="user.status === 'ACTIVE' ? 'badge-up' : 'badge-down'">
              {{ user.status === 'ACTIVE' ? '启用' : '停用' }}
            </span>
          </td>
          <td>{{ user.lastLoginAt ?? '—' }}</td>
          <td class="row-actions">
            <button class="btn btn-ghost" type="button" @click="startEdit(user)">编辑</button>
            <button class="btn btn-ghost" type="button" @click="onResetPassword(user)">重置密码</button>
            <button class="btn btn-ghost" type="button" @click="onToggleStatus(user)">
              {{ user.status === 'ACTIVE' ? '停用' : '启用' }}
            </button>
          </td>
        </tr>
        <tr v-if="!records.length">
          <td colspan="6" class="empty">暂无用户</td>
        </tr>
      </tbody>
    </table>
  </section>
</template>

<style scoped>
.user-form {
  display: flex;
  flex-wrap: wrap;
  gap: var(--spacing-12);
  align-items: end;
}

.field-inline {
  min-width: 150px;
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

.form-actions {
  display: flex;
  gap: var(--spacing-8);
}

.row-actions {
  display: flex;
  gap: var(--spacing-8);
  flex-wrap: wrap;
}
</style>
