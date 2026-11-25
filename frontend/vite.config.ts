import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import path from 'node:path'

// https://vitejs.dev/config/
export default defineConfig(({ mode }) => {
  // 可通过 .env.* 覆盖
  const env = loadEnv(mode, process.cwd(), '')

  return {
    plugins: [vue()],

    resolve: {
      alias: {
        '@': path.resolve(__dirname, 'src'),
      },
    },

    // ------- 代理（开发期 / Docker 网络内） -------
    // 前端页面发出的 /api/v1/* 和 /health 请求 → 转发到 backend 服务
    // 容器内 → http://backend:8000
    // 宿主机开发 → http://localhost:8000（如需切换改这里）
    server: {
      host: '0.0.0.0',
      port: 5173,
      proxy: {
        '/api': {
          target: env.VITE_PROXY_TARGET || 'http://backend:8000',
          changeOrigin: true,
        },
        // Dashboard 调 /health 不走 /api，单独代理
        '/health': {
          target: env.VITE_PROXY_TARGET || 'http://backend:8000',
          changeOrigin: true,
        },
      },
    },

    // 生产构建
    build: {
      outDir: 'dist',
      sourcemap: false,
    },
  }
})
