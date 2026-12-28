import { defineConfig, devices } from '@playwright/test'

/** README screenshots from a running production stack (not part of the test runs):
 *   npx playwright test --config scripts/screenshots.config.ts
 */
export default defineConfig({
  testDir: '.',
  testMatch: 'screenshots.spec.ts',
  timeout: 120_000,
  workers: 1,
  reporter: [['list']],
  use: {
    ...devices['Desktop Chrome'],
    baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:8080',
    // Page transitions off: checks and screenshots see each page at rest, not mid-fade.
    reducedMotion: 'reduce',
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 1,
  },
})
