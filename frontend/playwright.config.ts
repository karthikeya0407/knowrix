import { defineConfig, devices } from '@playwright/test'

/**
 * Browser tests against a running production stack (Frontend Phase 6):
 *   docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build --wait
 *   E2E_BASE_URL=http://localhost:8080 npx playwright test
 * "localhost" matters: browsers keep the Secure session cookie on localhost without HTTPS.
 */
export default defineConfig({
  testDir: './e2e',
  timeout: 90_000,
  expect: { timeout: 30_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [['list']],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:8080',
    // Page transitions off: checks and screenshots see each page at rest, not mid-fade.
    reducedMotion: 'reduce',
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
})
