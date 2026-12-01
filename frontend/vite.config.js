import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The dev server proxies /api to FastAPI so the refresh cookie stays same-origin.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    allowedHosts: ['950b-103-174-5-94.ngrok-free.app'],
    proxy: {
      '/api': 'http://localhost:8000',
      '/health': 'http://localhost:8000',
    },
  },
})
