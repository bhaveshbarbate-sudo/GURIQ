import { test, expect, Page } from '@playwright/test';

const BASE_URL = process.env.PLAYWRIGHT_BASE_URL || 'http://localhost:3005';

async function waitForNetworkIdle(page: Page, timeout = 5000) {
  await page.waitForLoadState('networkidle', { timeout });
}

async function takeScreenshot(page: Page, name: string) {
  await page.screenshot({ path: `screenshots/${name}.png`, fullPage: true });
}

// Use a valid email format that passes backend validation
const testEmail = 'testuser+guriq@gmail.com';
const testPassword = 'TestPass123!';
const testName = 'Test User';

test.describe('GURIQ Auth Flow', () => {
  test('Nova page loads and works', async ({ page }) => {
    // Go to Nova (already authenticated via storage state)
    await page.goto(`${BASE_URL}/nova`);
    await waitForNetworkIdle(page);
    await takeScreenshot(page, '03-nova-page');

    // Check for Nova chat interface - look for "Nova" in the desktop header
    await expect(page.locator('h1.text-xl.font-bold:has-text("Nova")').first()).toBeVisible();
  });

  test('Roadmap page loads', async ({ page }) => {
    await page.goto(`${BASE_URL}/roadmap`);
    await waitForNetworkIdle(page);
    await takeScreenshot(page, '05-roadmap-page');

    // Check for roadmap content - look for "Your roadmap" heading
    await expect(page.locator('h1:has-text("Your roadmap")')).toBeVisible();
  });

  test('Missions page loads', async ({ page }) => {
    await page.goto(`${BASE_URL}/missions`);
    await waitForNetworkIdle(page);
    await takeScreenshot(page, '06-missions-page');

    // Check for missions content
    await expect(page.locator('h1:has-text("Missions")')).toBeVisible();
  });

  test('Progress page loads', async ({ page }) => {
    await page.goto(`${BASE_URL}/progress`);
    await waitForNetworkIdle(page);
    await takeScreenshot(page, '07-progress-page');

    // Check for progress content - heading is "Your growth"
    await expect(page.locator('h1:has-text("Your growth")')).toBeVisible();
  });

  test('Profile page loads', async ({ page }) => {
    await page.goto(`${BASE_URL}/profile`);
    await waitForNetworkIdle(page);
    await takeScreenshot(page, '08-profile-page');

    // Check for profile content
    await expect(page.locator('h1:has-text("Profile")')).toBeVisible();
  });

  test('Dashboard page loads', async ({ page }) => {
    await page.goto(`${BASE_URL}/dashboard`);
    await waitForNetworkIdle(page);
    await takeScreenshot(page, '09-dashboard-page');

    // Check for dashboard content - greeting heading
    await expect(page.locator('h1:has-text("Good")')).toBeVisible();
  });
});