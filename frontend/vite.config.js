import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    host: '127.0.0.1',
    strictPort: true,
    watch: {
      ignored: [
        '**/.git/**',
        '**/.idea/**',
        '**/node_modules/**',
        '**/dist/**',
        '**/*.log',
        '**/backend/**',
        '**/computer-vision/**',
        '**/ocr-evaluation/**',
      ],
    },
  },
  optimizeDeps: {
    include: ['react', 'react-dom', 'lucide-react', 'marked'],
  },
})
