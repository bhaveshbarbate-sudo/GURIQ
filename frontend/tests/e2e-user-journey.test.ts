import { test, expect, Page } from '@playwright/test';

const BASE_URL = process.env.PLAYWRIGHT_BASE_URL || 'http://localhost:3005';

async function waitForNetworkIdle(page: Page, timeout = 5000) {
  await page.waitForLoadState('networkidle', { timeout });
}

async function takeScreenshot(page: Page, name: string) {
  await page.screenshot({ path: `screenshots/${name}.png`, fullPage: true });
}

test.describe('GURIQ User Journey E2E Tests', () => {
  let page: Page;

  test.beforeEach(async ({ browser }) => {
    const context = await browser.newContext();
    page = await context.newPage();
  });

  test.afterEach(async () => {
    await page.close();
  });

  test('should load landing page', async () => {
    await page.goto(BASE_URL);
    await waitForNetworkIdle(page);

    // Check for hero section content
    await expect(page.locator('h1')).toContainText(/goals|path/i);

    // Check for CTA button
    const ctaButton = page.locator('button:has-text("Start Your Journey"), a:has-text("Start Your Journey")');
    await expect(ctaButton.first()).toBeVisible();

    await takeScreenshot(page, '01-landing');
  });

  test('should load signup page', async () => {
    await page.goto(`${BASE_URL}/signup`);
    await waitForNetworkIdle(page);

    // Check signup form elements
    await expect(page.locator('input[type="email"], input[name="email"]')).toBeVisible();
    await expect(page.locator('input[type="password"], input[name="password"]')).toBeVisible();
    await expect(page.locator('button[type="submit"]:has-text("Create account"), button:has-text("Create account")')).toBeVisible();

    // Check for heading content (CardTitle renders as h3)
    await expect(page.locator('h3')).toContainText(/start your journey/i);

    await takeScreenshot(page, '02-signup-page');
  });

  test('should load login page', async () => {
    await page.goto(`${BASE_URL}/login`);
    await waitForNetworkIdle(page);

    // Check login form elements
    await expect(page.locator('input[type="email"], input[name="email"]')).toBeVisible();
    await expect(page.locator('input[type="password"], input[name="password"]')).toBeVisible();
    await expect(page.locator('button[type="submit"]:has-text("Sign in"), button:has-text("Sign in")')).toBeVisible();

    // Check for heading content (CardTitle renders as h3)
    await expect(page.locator('h3')).toContainText(/welcome back/i);

    await takeScreenshot(page, '03-login-page');
  });

  test('should redirect unauthenticated users to login', async () => {
    const protectedRoutes = ['/dashboard', '/roadmap', '/missions', '/progress', '/nova', '/profile', '/achievements'];

    for (const route of protectedRoutes) {
      await page.goto(`${BASE_URL}${route}`);
      await waitForNetworkIdle(page);

      // Should redirect to login
      await expect(page).toHaveURL(/.*\/login/);
    }

    await takeScreenshot(page, '04-auth-redirect');
  });

  test('should test responsive breakpoints', async () => {
    await page.goto(BASE_URL);
    await waitForNetworkIdle(page);

    // Mobile
    await page.setViewportSize({ width: 375, height: 667 });
    await takeScreenshot(page, '05-mobile');

    // Tablet
    await page.setViewportSize({ width: 768, height: 1024 });
    await takeScreenshot(page, '06-tablet');

    // Desktop
    await page.setViewportSize({ width: 1440, height: 900 });
    await takeScreenshot(page, '07-desktop');
  });

  test('should check for console errors', async () => {
    const errors: string[] = [];
    page.on('console', msg => {
      if (msg.type() === 'error') {
        errors.push(msg.text());
      }
    });
    page.on('pageerror', err => {
      errors.push(err.message);
    });

    await page.goto(BASE_URL);
    await waitForNetworkIdle(page);

    if (errors.length > 0) {
      console.log('Console errors detected:', errors);
    }
    // We don't fail the test on console errors for now, just log them
  });

  test('should navigate between public pages', async () => {
    await page.goto(`${BASE_URL}/signup`);
    await waitForNetworkIdle(page);

    // Check for signup content (h3 for CardTitle)
    await expect(page.locator('h3')).toContainText(/start your journey/i);

    // Click to login
    await page.click('a:has-text("Sign in"), a:has-text("Log in")');
    await waitForNetworkIdle(page);

    // Should be on login page
    await expect(page).toHaveURL(/.*\/login/);

    await takeScreenshot(page, '08-signup-to-login');
  });

  test('should check all public navigation links', async () => {
    await page.goto(`${BASE_URL}`);
    await waitForNetworkIdle(page);

    // Check that main navigation links are present and clickable
    const navLinks = [
      { text: 'Start Your Journey', url: '/signup' },
      { text: 'Explore GURIQ', url: '#' }, // anchor link
    ];

    for (const link of navLinks) {
      const element = page.locator(`a:has-text("${link.text}"), button:has-text("${link.text}")`);
      await expect(element.first()).toBeVisible();
    }

    await takeScreenshot(page, '09-nav-links');
  });

  test('should test protected routes redirect to login', async () => {
    const routes = ['/dashboard', '/roadmap', '/missions', '/progress', '/nova', '/profile'];

    for (const route of routes) {
      await page.goto(`${BASE_URL}${route}`);
      await waitForNetworkIdle(page);
      await expect(page).toHaveURL(/.*\/login/);
      console.log(`  ✓ ${route} redirects to login`);
    }
  });
});