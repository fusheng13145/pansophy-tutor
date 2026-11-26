import { defineStore } from 'pinia'

const THEME_KEY = 'pansophy.theme'

export type ThemePreference = 'light' | 'dark' | 'system'
export type ResolvedTheme = 'light' | 'dark'

function readPreference(): ThemePreference {
  const raw = localStorage.getItem(THEME_KEY)
  return raw === 'light' || raw === 'dark' || raw === 'system' ? raw : 'light'
}

function systemTheme(): ResolvedTheme {
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

/** 明暗主题偏好：明色 / 暗色 / 跟随系统；默认明色，选择持久化到本地。 */
export const useThemeStore = defineStore('theme', {
  state: () => ({
    preference: readPreference(),
  }),
  getters: {
    effectiveTheme(state): ResolvedTheme {
      return state.preference === 'system' ? systemTheme() : state.preference
    },
    isLight(): boolean {
      return this.effectiveTheme === 'light'
    },
  },
  actions: {
    apply() {
      document.documentElement.dataset.theme = this.effectiveTheme
    },
    setPreference(preference: ThemePreference) {
      this.preference = preference
      localStorage.setItem(THEME_KEY, preference)
      this.apply()
    },
    /** 循环切换：明色 → 暗色 → 跟随系统 → 明色。 */
    cycle() {
      const next: Record<ThemePreference, ThemePreference> = {
        light: 'dark',
        dark: 'system',
        system: 'light',
      }
      this.setPreference(next[this.preference])
    },
  },
})
