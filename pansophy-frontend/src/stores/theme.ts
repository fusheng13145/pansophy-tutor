import { defineStore } from 'pinia'

const THEME_KEY = 'pansophy.theme'

export type Theme = 'dark' | 'light'

function readTheme(): Theme {
  return localStorage.getItem(THEME_KEY) === 'light' ? 'light' : 'dark'
}

/** 明暗主题偏好；默认暗色，选择持久化到本地。 */
export const useThemeStore = defineStore('theme', {
  state: () => ({
    theme: readTheme(),
  }),
  getters: {
    isLight: (state) => state.theme === 'light',
  },
  actions: {
    apply() {
      document.documentElement.dataset.theme = this.theme
    },
    setTheme(theme: Theme) {
      this.theme = theme
      localStorage.setItem(THEME_KEY, theme)
      this.apply()
    },
    toggle() {
      this.setTheme(this.theme === 'light' ? 'dark' : 'light')
    },
  },
})
