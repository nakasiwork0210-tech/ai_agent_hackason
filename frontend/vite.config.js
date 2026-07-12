import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// dev時はバックエンド(FastAPI :8000)へプロキシ。build時は backend/main.py が dist を配信。
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/frame': 'http://localhost:8000',
      '/health': 'http://localhost:8000',
      '/api': 'http://localhost:8000',
      '/ws': { target: 'ws://localhost:8000', ws: true },
    },
  },
  build: { outDir: 'dist' },
})
