import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // The page calls /api on its own address. On the live site, vercel.json does the same.
  server: { proxy: { '/api': 'http://localhost:8000' } },
})
