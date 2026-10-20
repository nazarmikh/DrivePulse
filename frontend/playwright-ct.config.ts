import { defineConfig } from '@playwright/experimental-ct-react'
import path from 'node:path'
export default defineConfig({
  testDir: './tests/components', outputDir: './test-results/components', workers: 1,
  use: { ctPort: 3188, viewport: { width: 1280, height: 900 }, ctViteConfig: {
    resolve: { alias: { '@': path.resolve(__dirname) } },
  } },
})
