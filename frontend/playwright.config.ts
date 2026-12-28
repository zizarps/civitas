import { defineConfig } from '@playwright/test'

/** Runs against a live demo stack: `docker compose up`, or the local dev servers. */
export default defineConfig({
  testDir: './e2e',
  timeout: 30_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  // The CI runner has two cores, which also run the whole stack.
  workers: process.env.CI ? 1 : 3,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['list'], ['github'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:5173',
    channel: process.env.E2E_CHANNEL,
    locale: 'es-CL',
    viewport: { width: 1440, height: 900 },
    trace: 'retain-on-failure',
  },
})
