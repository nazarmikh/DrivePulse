import { defineConfig } from '@playwright/test'

// Exercise the already-running scripted preview, never start fixture/live servers.
export default defineConfig({
  testDir: './tests/palette', outputDir: './test-results/palette', workers: 1,
  timeout: 60000, expect: { timeout: 15000 },
  use: { baseURL: process.env.DRIVEPULSE_PALETTE_URL || 'http://127.0.0.1:3000', trace: 'retain-on-failure' },
  projects: [
    { name: 'desktop', use: { browserName: 'chromium', viewport: { width: 1280, height: 900 } } },
    { name: 'mobile', use: { browserName: 'chromium', viewport: { width: 360, height: 800 }, isMobile: true, hasTouch: true } },
  ],
})
