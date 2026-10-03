import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: './tests',
  timeout: 60000,
  expect: {
    timeout: 15000
  },
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: 0,
  workers: 1,
  reporter: 'list',
  use: {
    // P0.6: this pointed at `frontend-3a9amx788-guriq.vercel.app`, an
    // obsolete per-deployment slug that now returns HTTP 410 Gone. Tests that
    // relied on this baseURL could not run against anything. The canonical
    // production frontend is the project-level alias below.
    //
    // Override per-environment with PLAYWRIGHT_BASE_URL, e.g.
    //   PLAYWRIGHT_BASE_URL=http://localhost:3000 npm run test:e2e
    baseURL: process.env.PLAYWRIGHT_BASE_URL || 'https://guriq-frontend.vercel.app',
    trace: 'on-first-retry',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
});
