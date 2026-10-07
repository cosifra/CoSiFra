import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import cesium from 'vite-plugin-cesium'
import { fileURLToPath, URL } from 'node:url'

// Set to the backend's compose service name when running containerized.
const backendHost = process.env.DASHBOARD_BACKEND_HOST || '127.0.0.1'
const inContainer = Boolean(process.env.DASHBOARD_BACKEND_HOST)

export default defineConfig({
  plugins: [vue(), cesium()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url))
    }
  },
  server: {
    port: 5173,
    open: !inContainer, // no display to open a browser against inside the container
    proxy: {
      '/api': `http://${backendHost}:8000`,
      '/ws': {
        target: `ws://${backendHost}:8000`,
        ws: true
      }
    }
  }
})
