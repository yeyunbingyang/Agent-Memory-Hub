import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  // 所有模块共用同一套主题，避免按路由加载样式时覆盖公共控件。
  build: { cssCodeSplit: false },
  css: { modules: { generateScopedName: 'ah_[local]_[hash:base64:5]' } },
})
