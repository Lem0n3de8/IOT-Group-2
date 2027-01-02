import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

// In development, requests to /api are forwarded to the Pi service, so the browser
// only ever talks to one origin (the same setup as the planned Caddy proxy on the Pi).
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const piUrl = env.PI_URL || 'http://localhost:8000'
  return {
    plugins: [react()],
    // Swagger UI (API docs tab) is one ~1.6 MB chunk, loaded only when that tab is opened.
    build: { chunkSizeWarningLimit: 1800 },
    server: {
      port: 5173,
      proxy: {
        '/api': { target: piUrl, changeOrigin: true },
        '/openapi.json': { target: piUrl, changeOrigin: true },
      },
    },
  }
})
