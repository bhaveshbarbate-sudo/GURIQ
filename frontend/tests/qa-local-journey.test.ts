import { test, expect, Page } from '@playwright/test';

const BASE_URL = process.env.PLAYWRIGHT_BASE_URL || 'http://localhost:3005';

async function waitForNetworkIdle(page: Page, timeout = 5000) {
  await page.waitForLoadState('networkidle', { timeout });
}

test.describe('GURIQ Local Full Journey', () => {
  let page: Page;

  test.beforeEach(async ({ browser }) => {
    const context = await browser.newContext();
    page = await context.newPage();
  });

  test.afterEach(async () => {
    await page.close();
  });

  test('complete user journey', async () => {
    const uniqueEmail = `qa-journey-${Date.now()}@example.com`;
    const password = 'TestPass123!';

    // 1. Landing
    await page.goto(BASE_URL);
    await waitForNetworkIdle(page);
    await expect(page).toHaveURL(/.*\/$/);

    // 2. Signup
    await page.goto(`${BASE_URL}/signup`);
    await waitForNetworkIdle(page);
    await page.fill('input[name="fullName"], input[id="fullName"]', 'QA Journey');
    await page.fill('input[name="email"], input[id="email"]', uniqueEmail);
    await page.fill('input[name="password"], input[id="password"]', password);
    await page.click('button[type="submit"]:has-text("Create account")');
    await waitForNetworkIdle(page);
    await expect(page).toHaveURL(/.*\/introduction/);

    // 3. Introduction - 5 questions (use exact backend-validated strings)
    await page.fill('input[type="text"]', 'QA Journey');
    await page.click('button:has-text("Next")');
    await page.click('button:has-text("Studies")');
    await page.click('button:has-text("Next")');
    await page.fill('textarea', 'Learn to build AI products with Python');
    await page.click('button:has-text("Next")');
    await page.click('button:has-text("I don\'t know where to start")');
    await page.click('button:has-text("Next")');
    await page.click('button:has-text("30-60 minutes")');
    await page.click('button:has-text("Start My Journey")');
    await waitForNetworkIdle(page);
    // After intro, user goes to dashboard but may be redirected to onboarding
    await page.waitForURL(/.*\/(dashboard|onboarding)/, { timeout: 15000 });

    // 4. Dashboard - personalized greeting
    await expect(page.locator('h1')).toBeVisible({ timeout: 10000 });

    // 5. Roadmap
    await page.goto(`${BASE_URL}/roadmap`);
    await waitForNetworkIdle(page);
    await expect(page.locator('h1:has-text("Your roadmap")')).toBeVisible({ timeout: 10000 });

    // 6. Missions
    await page.goto(`${BASE_URL}/missions`);
    await waitForNetworkIdle(page);
    await expect(page.locator('h1:has-text("Today\'s missions")')).toBeVisible({ timeout: 10000 });

    // 7. Nova - check for the chat area (desktop h1 is hidden behind mobile menu in test)
    await page.goto(`${BASE_URL}/nova`);
    await waitForNetworkIdle(page);
    await expect(page.locator('h1.font-bold:has-text("Nova")')).toBeVisible({ timeout: 10000 });

    // 8. Progress
    await page.goto(`${BASE_URL}/progress`);
    await waitForNetworkIdle(page);
    await expect(page.locator('h1:has-text("Your growth")')).toBeVisible({ timeout: 10000 });

    // 9. Achievements
    await page.goto(`${BASE_URL}/achievements`);
    await waitForNetworkIdle(page);
    await expect(page.locator('h1:has-text("Achievements")')).toBeVisible({ timeout: 10000 });

    // 10. Profile
    await page.goto(`${BASE_URL}/profile`);
    await waitForNetworkIdle(page);
    await expect(page.locator('h1:has-text("Profile")')).toBeVisible({ timeout: 10000 });

    // 11. Logout
    await page.click('button:has-text("Log out")');
    await waitForNetworkIdle(page);
    await expect(page).toHaveURL(/.*\/login/);

    // 12. Login - handle redirect chain through onboarding
    await page.goto(`${BASE_URL}/login`);
    await waitForNetworkIdle(page);
    await page.fill('input[name="email"], input[id="email"]', uniqueEmail);
    await page.fill('input[name="password"], input[id="password"]', password);
    await page.click('button[type="submit"]:has-text("Sign in")');
    await waitForNetworkIdle(page);
    // Could redirect to onboarding first
    await page.waitForURL(/.*\/(onboarding|dashboard)/, { timeout: 15000 });

    // Check console errors
    const consoleErrors: string[] = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text());
    });
    const failedRequests: string[] = [];
    page.on('requestfailed', (req) => failedRequests.push(`${req.method()} ${req.url()}: ${req.failure()?.errorText}`));

    // Navigate through all pages to capture errors
    for (const path of ['/dashboard', '/roadmap', '/missions', '/nova', '/progress', '/achievements', '/profile']) {
      await page.goto(`${BASE_URL}${path}`);
      await waitForNetworkIdle(page);
    }

    if (consoleErrors.length > 0) {
      console.log('CONSOLE ERRORS:', consoleErrors.slice(0, 10));
    }
    if (failedRequests.length > 0) {
      console.log('FAILED REQUESTS:', failedRequests.slice(0, 10));
    }
  });
});