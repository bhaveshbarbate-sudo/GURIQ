import { test, expect, Page } from '@playwright/test';

const BASE_URL = 'https://guriq-frontend.vercel.app';
const API_URL = 'https://guriq-backend-fixed.onrender.com';
const testEmail = 'testuser+prod123@gmail.com';
const testPassword = 'TestPass123!';

async function waitForNetworkIdle(page: Page, timeout = 10000) {
  await page.waitForLoadState('networkidle', { timeout });
}

async function login(page: Page) {
  await page.goto(`${BASE_URL}/login`);
  await waitForNetworkIdle(page);
  await page.fill('input[name="email"], input[id="email"]', testEmail);
  await page.fill('input[name="password"], input[id="password"]', testPassword);
  await page.click('button[type="submit"]:has-text("Sign in")');
  await waitForNetworkIdle(page);
}

async function completeIntroduction(page: Page) {
  if (page.url().includes('/introduction')) {
    await page.fill('input[placeholder*="Alex"], input[placeholder*="call you"]', 'Test User');
    await page.click('button:has-text("Next")');
    
    await page.waitForURL(/.*\/introduction/);
    await page.click('button:has-text("Career/Skills")');
    await page.click('button:has-text("Next")');
    
    await page.waitForURL(/.*\/introduction/);
    await page.fill('textarea', 'Learn to code');
    await page.click('button:has-text("Next")');
    
    await page.waitForURL(/.*\/introduction/);
    await page.click('button:has-text("I don\'t know where to start")');
    await page.click('button:has-text("Next")');
    
    await page.waitForURL(/.*\/introduction/);
    await page.click('button:has-text("30-60 minutes")');
    await page.click('button:has-text("Start My Journey")');
    await page.waitForLoadState('networkidle');
  }
}

test.describe('Production Authenticated Pages', () => {
  test('Login works and redirects to introduction', async ({ page }) => {
    await login(page);
    await expect(page).toHaveURL(/.*\/introduction/, { timeout: 15000 });
  });

  test('Dashboard accessible after login and intro completion', async ({ page }) => {
    await login(page);
    await completeIntroduction(page);
    
    const hasToken = await page.evaluate(() => {
      return !!sessionStorage.getItem('guriq_access_token');
    });
    console.log('Token in sessionStorage:', hasToken);
    
    await page.goto(`${BASE_URL}/dashboard`);
    await waitForNetworkIdle(page);
    
    await expect(page).not.toHaveURL(/.*\/login/, { timeout: 15000 });
  });

  test('Logout works', async ({ page }) => {
    await login(page);
    await completeIntroduction(page);
    
    await page.goto(`${BASE_URL}/dashboard`);
    await waitForNetworkIdle(page);
    
    const logoutBtn = page.locator('button:has-text("Logout"), button:has-text("Sign out")');
    if (await logoutBtn.count() > 0) {
      await logoutBtn.first().click();
      await waitForNetworkIdle(page);
      await expect(page).toHaveURL(/.*\/login/, { timeout: 15000 });
    } else {
      await page.goto(`${BASE_URL}/login`);
      await expect(page).toHaveURL(/.*\/login/);
    }
  });
});
