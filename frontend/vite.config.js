import { fileURLToPath, URL } from 'node:url'

import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(() => {
  const apiTarget = process.env.XINGTU_API_TARGET || 'http://127.0.0.1:8000'
  return {
    plugins: [vue()],
    resolve: {
      alias: {
        '@': fileURLToPath(new URL('./src', import.meta.url)),
      },
    },
    server: {
      proxy: {
        '/api': {
          // 默认明确使用 IPv4；也可用 XINGTU_API_TARGET 指向另一端口做隔离验证。
          target: apiTarget,
          changeOrigin: true,
        },
      },
    },
  }
})
