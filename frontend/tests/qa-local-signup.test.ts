import { test, expect, Page } from '@playwright/test';

const BASE_URL = process.env.PLAYWRIGHT_BASE_URL || 'http://localhost:3005';

test.describe('GURIQ Local Auth Flow', () => {
  let page: Page;

  test.beforeEach(async ({ browser }) => {
    const context = await browser.newContext();
    page = await context.newPage();
  });

  test.afterEach(async () => {
    await page.close();
  });

  test('full signup and login flow', async () => {
    const uniqueEmail = `qa-local-${Date.now()}@example.com`;

    // Signup
    await page.goto(`${BASE_URL}/signup`);
    await page.waitForLoadState('networkidle');

    await page.fill('input[name="fullName"], input[id="fullName"]', 'QA Local');
    await page.fill('input[name="email"], input[id="email"]', uniqueEmail);
    await page.fill('input[name="password"], input[id="password"]', 'TestPass123!');
    await page.click('button[type="submit"]:has-text("Create account")');
    await page.waitForLoadState('networkidle');

    // Should redirect away from signup
    await expect(page).not.toHaveURL(/.*\/signup/);
    await expect(page).toHaveURL(/.*\/introduction/);

    // Test logout via sidebar (no /logout page exists)
    await page.goto(`${BASE_URL}/dashboard`);
    await page.waitForLoadState('networkidle');
    // Click logout button in sidebar
    await page.click('button:has-text("Log out")');
    await page.waitForLoadState('networkidle');
    await expect(page).toHaveURL(/.*\/login/);

    // Login
    await page.goto(`${BASE_URL}/login`);
    await page.waitForLoadState('networkidle');
    await page.fill('input[name="email"], input[id="email"]', uniqueEmail);
    await page.fill('input[name="password"], input[id="password"]', 'TestPass123!');
    await page.click('button[type="submit"]:has-text("Sign in")');
    await page.waitForLoadState('networkidle');
    await expect(page).toHaveURL(/.*\/introduction/);
  });
});