<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { registerApi } from '@/api/auth'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()

const username = ref('')
const nickname = ref('')
const password = ref('')
const confirm = ref('')
const error = ref('')
const loading = ref(false)

async function onSubmit() {
  error.value = ''
  if (!username.value.trim() || !password.value) {
    error.value = '请输入账号和密码'
    return
  }
  if (password.value !== confirm.value) {
    error.value = '两次输入的密码不一致'
    return
  }
  loading.value = true
  try {
    const resp = await registerApi({
      username: username.value.trim(),
      password: password.value,
      nickname: nickname.value.trim() || undefined,
    })
    userStore.setAuth(resp.data)
    await router.push({ name: 'home' })
  } catch (e) {
    error.value = e instanceof Error ? e.message : '注册失败'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="auth-page">
    <div class="auth-card">
      <h1 class="auth-title">注册学生账号</h1>
      <p class="auth-subtitle">注册即默认学生角色，教师与管理员由后台分配</p>

      <form class="form" @submit.prevent="onSubmit">
        <label class="field">
          <span class="field-label">账号</span>
          <input v-model="username" type="text" autocomplete="username" placeholder="请输入账号" />
        </label>
        <label class="field">
          <span class="field-label">昵称（可选）</span>
          <input v-model="nickname" type="text" placeholder="展示昵称" />
        </label>
        <label class="field">
          <span class="field-label">密码</span>
          <input v-model="password" type="password" autocomplete="new-password" placeholder="至少 8 位，含字母和数字" />
        </label>
        <label class="field">
          <span class="field-label">确认密码</span>
          <input v-model="confirm" type="password" autocomplete="new-password" placeholder="再次输入密码" />
        </label>

        <p v-if="error" class="form-error">{{ error }}</p>

        <button class="btn btn-primary" type="submit" :disabled="loading">
          {{ loading ? '注册中…' : '注册并进入' }}
        </button>
      </form>

      <p class="auth-alt">
        已有账号？<router-link :to="{ name: 'login' }">返回登录</router-link>
      </p>
    </div>
  </div>
</template>
