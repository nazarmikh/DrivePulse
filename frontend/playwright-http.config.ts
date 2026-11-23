import { defineConfig } from '@playwright/test'
const frontendPort = Number(process.env.DRIVEPULSE_HTTP_TEST_FRONTEND_PORT || 3190)
const apiPort = Number(process.env.DRIVEPULSE_HTTP_TEST_API_PORT || 8188)
if (![frontendPort, apiPort].every(p => Number.isInteger(p) && p > 0 && p < 65536)) throw new Error('Invalid local test port')
export default defineConfig({
  testDir: './tests/http', outputDir: './test-results/http', workers: 1, fullyParallel: false,
  timeout: 60000, expect: { timeout: 15000 }, use: { baseURL: `http://127.0.0.1:${frontendPort}`, trace: 'retain-on-failure' },
  webServer: { command: `pnpm dev --hostname 127.0.0.1 --port ${frontendPort}`, url: `http://127.0.0.1:${frontendPort}/workspace`, timeout: 120000,
    env: { NEXT_PUBLIC_DRIVEPULSE_API_URL: `http://127.0.0.1:${apiPort}`, NEXT_PUBLIC_DRIVEPULSE_FIXTURES: '0', NEXT_PUBLIC_DRIVEPULSE_PROVIDER: process.env.DRIVEPULSE_HTTP_TEST_MODE === 'anthropic' ? 'anthropic' : 'scripted', DRIVEPULSE_TEST_DIST_DIR: process.env.DRIVEPULSE_HTTP_TEST_DIST_DIR || '.next-http' } },
})
