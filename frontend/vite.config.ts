import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// In development the API runs separately (uv run python -m uvicorn app.main:app --port 8001).
// The app calls /api on its own address and Vite forwards it, so the browser sees one origin:
// no CORS, and the refresh cookie (SameSite=Strict) is sent.
const api = process.env.KNOWRIX_API_URL ?? 'http://127.0.0.1:8001'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: { '/api': { target: api, changeOrigin: false } },
  },
  preview: { port: 4173, proxy: { '/api': { target: api } } },
  build: { sourcemap: false },
  test: {
    environment: 'jsdom',
    // Browser tests (e2e/) run with Playwright against a running stack, not here.
    include: ['src/**/*.test.{ts,tsx}'],
    setupFiles: ['./src/test/setup.ts'],
    css: false,
    restoreMocks: true,
  },
})
