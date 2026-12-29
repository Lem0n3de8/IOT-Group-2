import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

// In development, requests to /api are forwarded to the Pi service, so the browser
// only ever talks to one origin (the same setup as the planned Caddy proxy on the Pi).
// Port 5174 so UI1 (5173) and UI2 can run side by side.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const piUrl = env.PI_URL || 'http://localhost:8000'
  return {
    plugins: [react()],
    server: {
      port: 5174,
      proxy: {
        '/api': { target: piUrl, changeOrigin: true },
        '/health': { target: piUrl, changeOrigin: true },
      },
    },
  }
})
