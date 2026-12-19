import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// `pnpm worker` (`wrangler.toml` `[dev]`) serves the API and preview cards.
const WORKER = 'http://localhost:7450'

export default defineConfig({
  root: 'www',
  plugins: [react()],
  build: { outDir: '../dist', emptyOutDir: true },
  server: {
    port: 7451,
    host: true,
    allowedHosts: true,  // trusted-tailnet dev server, reached by bare MagicDNS name
    proxy: { '/api': WORKER, '/og': WORKER },
  },
  test: { root: '.', include: ['{src,www/src}/**/*.test.ts'] },
})
