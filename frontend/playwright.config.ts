import { defineConfig } from '@playwright/test'
export default defineConfig({
  testDir: './tests/e2e', outputDir: './test-results/e2e', fullyParallel: false, workers: 1,
  use: { baseURL: 'http://127.0.0.1:3187', trace: 'retain-on-failure' },
  projects: [
    { name: 'desktop', use: { browserName: 'chromium', viewport: { width: 1280, height: 900 } } },
    { name: 'mobile', use: { browserName: 'chromium', viewport: { width: 360, height: 800 }, isMobile: true, hasTouch: true } },
  ],
  webServer: { command: 'pnpm dev --hostname 127.0.0.1 --port 3187', url: 'http://127.0.0.1:3187/workspace', reuseExistingServer: false, timeout: 120000, env: { NEXT_PUBLIC_DRIVEPULSE_FIXTURES: '1', DRIVEPULSE_TEST_DIST_DIR: '.next-test' } },
})
