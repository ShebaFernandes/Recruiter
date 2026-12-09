import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

export default defineConfig(({ command }) => ({
  // Canonical production builds must retain the approved consent and candidate-only flow.
  define: command === 'build' ? {
    'import.meta.env.VITE_API_URL': JSON.stringify('/api/v1'),
    'import.meta.env.VITE_LEGAL_CONTENT_APPROVED': JSON.stringify('true'),
    'import.meta.env.VITE_CANDIDATE_ONLY': JSON.stringify('true'),
  } : {},
  plugins: [react(), {
    name: 'canonical-local-host',
    configureServer(server) {
      server.middlewares.use((request, response, next) => {
        // OAuth returns to 127.0.0.1; its browser-binding cookie must start there too.
        if (request.headers.host === 'localhost:5174') {
          response.writeHead(302, { Location: `http://127.0.0.1:5174${request.url || '/'}` })
          response.end()
          return
        }
        next()
      })
    },
  }],
  // Keep responsive variants and logos independently cacheable, out of startup JS.
  build: { assetsInlineLimit: 0 },
  server: {
    port: 5174,
    strictPort: true,
    proxy: { '/api/v1': 'http://127.0.0.1:8010' },
  },
  test: { environment: 'jsdom', include: ['src/**/*.test.{ts,tsx}'] },
}))
