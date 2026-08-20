import { defineConfig, devices } from '@playwright/test';

/**
 * E2E config for the core vertical slice.
 *
 * Two web servers are launched:
 *  - backend on :8099 with a fresh seeded SQLite DB and the test-clock enabled
 *  - frontend preview on :4173 built to talk to the backend via /api proxy
 *
 * Tests run at desktop (1440x900) and mobile (390x844) via projects.
 */
const BACKEND_PORT = 8099;
const FRONTEND_PORT = 4173;

export default defineConfig({
  testDir: './specs',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 30_000,
  expect: { timeout: 10_000 },
  reporter: [['list'], ['html', { open: 'never', outputFolder: 'playwright-report' }]],
  outputDir: './test-results',
  use: {
    baseURL: `http://127.0.0.1:${FRONTEND_PORT}`,
    trace: 'on',
    screenshot: 'only-on-failure',
    // Deterministic rendering: disable animations.
    launchOptions: { args: ['--force-prefers-reduced-motion'] },
  },
  projects: [
    {
      name: 'desktop',
      use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } },
    },
    {
      name: 'mobile',
      use: { ...devices['Pixel 7'], viewport: { width: 390, height: 844 } },
    },
  ],
  webServer: [
    {
      command: 'bash ./scripts/start-backend.sh',
      port: BACKEND_PORT,
      reuseExistingServer: false,
      timeout: 60_000,
      stdout: 'pipe',
      stderr: 'pipe',
    },
    {
      command: `npm --prefix ../../frontend run preview -- --host 127.0.0.1 --port ${FRONTEND_PORT} --strictPort`,
      port: FRONTEND_PORT,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        VITE_BACKEND_PROXY: `http://127.0.0.1:${BACKEND_PORT}`,
      },
    },
  ],
});
