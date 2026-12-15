import { defineConfig, devices } from '@playwright/test';
import { API_URL, APP_URL, BACKEND_DIR, DATABASE_URL, PYTHON } from './e2e/env';

/**
 * End-to-end tests: a real browser against the real FastAPI backend and a
 * throwaway Postgres database that is wiped and seeded before every run.
 * See e2e/README.md for how to run them.
 */
export default defineConfig({
  testDir: './e2e',
  // The tests share one seeded database (attendance, imports), so run them
  // one at a time in a fixed order.
  fullyParallel: false,
  workers: 1,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  timeout: 30_000,
  expect: { timeout: 10_000 },
  reporter: process.env.CI ? [['github'], ['html', { open: 'never' }]] : [['list'], ['html', { open: 'never' }]],
  globalSetup: './e2e/global-setup.ts',
  use: {
    baseURL: APP_URL,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    // The PWA service worker only registers in production builds, but block it
    // anyway so cached responses can never leak between tests.
    serviceWorkers: 'block',
  },
  projects: [
    { name: 'setup', testMatch: /auth\.setup\.ts/ },
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
      dependencies: ['setup'],
    },
  ],
  webServer: [
    {
      // Backend on its own port so it never reuses a dev server pointed at a real database.
      command: `${PYTHON} -m uvicorn app.main:app --port ${new URL(API_URL).port}`,
      cwd: BACKEND_DIR,
      url: `${API_URL}/health`,
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
      env: {
        DATABASE_URL,
        SECRET_KEY: 'e2e-only-secret-key-not-used-anywhere-else',
        OPENAI_API_KEY: 'e2e-dummy',
        SENDGRID_API_KEY: 'e2e-dummy',
        ENVIRONMENT: 'test',
        DEBUG: 'false',
        ACCESS_TOKEN_EXPIRE_MINUTES: '120',
        BACKEND_CORS_ORIGINS: APP_URL,
        // One browser makes many calls from 127.0.0.1; the production limits would trip.
        RATE_LIMIT_PER_MINUTE: '100000',
        LOGIN_RATE_LIMIT_PER_MINUTE: '10000',
      },
    },
    {
      command: `npx vite --port ${new URL(APP_URL).port} --strictPort`,
      url: APP_URL,
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
      env: { VITE_API_URL: API_URL },
    },
  ],
});
