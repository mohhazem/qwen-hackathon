import { fileURLToPath } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vitest/config'

const app = fileURLToPath(new URL('./app', import.meta.url))

export default defineConfig({
  plugins: [vue()],
  resolve: {
    // Mirror Nuxt 4's srcDir aliases so `~/...` / `@/...` resolve in tests.
    alias: { '~': app, '@': app },
  },
  test: {
    environment: 'happy-dom',
    include: ['test/**/*.spec.ts'],
  },
})
