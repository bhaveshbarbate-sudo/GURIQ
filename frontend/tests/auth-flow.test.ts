import { test, expect, Page } from '@playwright/test';

const BASE_URL = 'https://frontend-3a9amx788-guriq.vercel.app';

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
  let page: Page;

  test.beforeEach(async ({ browser }) => {
    const context = await browser.newContext();
    page = await context.newPage();
  });

  test.afterEach(async () => {
    await page.close();
  });

  test('full signup and login flow', async () => {
    // Use a unique email for signup test
    const uniqueEmail = `testuser+${Date.now()}@gmail.com`;
    
    // Signup
    await page.goto(`${BASE_URL}/signup`);
    await waitForNetworkIdle(page);
    
    await page.fill('input[name="fullName"], input[id="fullName"]', testName);
    await page.fill('input[name="email"], input[id="email"]', uniqueEmail);
    await page.fill('input[name="password"], input[id="password"]', testPassword);
    await page.click('button[type="submit"]:has-text("Create account")');
    await waitForNetworkIdle(page);
    
    // Should redirect away from signup (to introduction since intro not completed)
    await expect(page).not.toHaveURL(/.*\/signup/);
    await expect(page).toHaveURL(/.*\/introduction/);
    await takeScreenshot(page, '01-after-signup');
    
    // Test logout
    await page.goto(`${BASE_URL}/logout`);
    await waitForNetworkIdle(page);
    await expect(page).toHaveURL(/.*\/login/);
    
    // Login with the new account
    await page.goto(`${BASE_URL}/login`);
    await waitForNetworkIdle(page);
    await page.fill('input[name="email"], input[id="email"]', uniqueEmail);
    await page.fill('input[name="password"], input[id="password"]', testPassword);
    await page.click('button[type="submit"]:has-text("Sign in")');
    await waitForNetworkIdle(page);
    // Should redirect to introduction
    await expect(page).toHaveURL(/.*\/introduction/);
    await takeScreenshot(page, '02-after-login');
  });

  test('Nova page loads and works', async () => {
    // Login with pre-existing test account
    await page.goto(`${BASE_URL}/login`);
    await waitForNetworkIdle(page);
    await page.fill('input[name="email"], input[id="email"]', testEmail);
    await page.fill('input[name="password"], input[id="password"]', testPassword);
    await page.click('button[type="submit"]:has-text("Sign in")');
    await waitForNetworkIdle(page);
    
    // Go to Nova
    await page.goto(`${BASE_URL}/nova`);
    await waitForNetworkIdle(page);
    await takeScreenshot(page, '03-nova-page');
    
    // Check for Nova chat interface - look for "Nova" in the header
    await expect(page.locator('h1:has-text("Nova")')).toBeVisible();
  });

  test('Roadmap page loads', async () => {
    await page.goto(`${BASE_URL}/login`);
    await waitForNetworkIdle(page);
    await page.fill('input[name="email"], input[id="email"]', testEmail);
    await page.fill('input[name="password"], input[id="password"]', testPassword);
    await page.click('button[type="submit"]:has-text("Sign in")');
    await waitForNetworkIdle(page);
    
    await page.goto(`${BASE_URL}/roadmap`);
    await waitForNetworkIdle(page);
    await takeScreenshot(page, '05-roadmap-page');
    
    // Check for roadmap content - look for "Your roadmap" heading
    await expect(page.locator('h1:has-text("Your roadmap")')).toBeVisible();
  });

  test('Missions page loads', async () => {
    await page.goto(`${BASE_URL}/login`);
    await waitForNetworkIdle(page);
    await page.fill('input[name="email"], input[id="email"]', testEmail);
    await page.fill('input[name="password"], input[id="password"]', testPassword);
    await page.click('button[type="submit"]:has-text("Sign in")');
    await waitForNetworkIdle(page);
    
    await page.goto(`${BASE_URL}/missions`);
    await waitForNetworkIdle(page);
    await takeScreenshot(page, '06-missions-page');
    
    // Check for missions content
    await expect(page.locator('h1:has-text("Missions")')).toBeVisible();
  });

  test('Progress page loads', async () => {
    await page.goto(`${BASE_URL}/login`);
    await waitForNetworkIdle(page);
    await page.fill('input[name="email"], input[id="email"]', testEmail);
    await page.fill('input[name="password"], input[id="password"]', testPassword);
    await page.click('button[type="submit"]:has-text("Sign in")');
    await waitForNetworkIdle(page);
    
    await page.goto(`${BASE_URL}/progress`);
    await waitForNetworkIdle(page);
    await takeScreenshot(page, '07-progress-page');
    
    // Check for progress content
    await expect(page.locator('h1:has-text("Progress")')).toBeVisible();
  });

  test('Profile page loads', async () => {
    await page.goto(`${BASE_URL}/login`);
    await waitForNetworkIdle(page);
    await page.fill('input[name="email"], input[id="email"]', testEmail);
    await page.fill('input[name="password"], input[id="password"]', testPassword);
    await page.click('button[type="submit"]:has-text("Sign in")');
    await waitForNetworkIdle(page);
    
    await page.goto(`${BASE_URL}/profile`);
    await waitForNetworkIdle(page);
    await takeScreenshot(page, '08-profile-page');
    
    // Check for profile content
    await expect(page.locator('h1:has-text("Profile")')).toBeVisible();
  });

  test('Dashboard page loads', async () => {
    await page.goto(`${BASE_URL}/login`);
    await waitForNetworkIdle(page);
    await page.fill('input[name="email"], input[id="email"]', testEmail);
    await page.fill('input[name="password"], input[id="password"]', testPassword);
    await page.click('button[type="submit"]:has-text("Sign in")');
    await waitForNetworkIdle(page);
    
    await page.goto(`${BASE_URL}/dashboard`);
    await waitForNetworkIdle(page);
    await takeScreenshot(page, '09-dashboard-page');
    
    // Check for dashboard content
    await expect(page.locator('h1:has-text("Dashboard")')).toBeVisible();
  });
});
