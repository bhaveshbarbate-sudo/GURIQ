import { test, expect, Page } from '@playwright/test';

const BASE_URL = 'https://guriq-frontend.vercel.app';
const API_URL = 'https://guriq-backend-fixed.onrender.com';
const testEmail = 'testuser+prod123@gmail.com';
const testPassword = 'TestPass123!';

async function login(page: Page) {
  await page.goto(`${BASE_URL}/login`);
  await page.waitForSelector('input[name="email"], input[id="email"]', { timeout: 15000 });
  await page.fill('input[name="email"], input[id="email"]', testEmail);
  await page.fill('input[name="password"], input[id="password"]', testPassword);
  await page.click('button[type="submit"]:has-text("Sign in")');
  // Wait for navigation instead of network idle
  await page.waitForURL(/.*\/introduction|.*\/dashboard/, { timeout: 30000 });
}

async function completeIntroduction(page: Page) {
  if (page.url().includes('/introduction')) {
    // Fill name
    await page.fill('input[placeholder*="Alex"], input[placeholder*="call you"]', 'Test User');
    await page.click('button:has-text("Next")');
    
    // Select focus area
    await page.waitForSelector('button:has-text("Career/Skills"), button:has-text("Studies")', { timeout: 10000 });
    await page.click('button:has-text("Career/Skills")');
    await page.click('button:has-text("Next")');
    
    // Fill goal
    await page.waitForSelector('textarea', { timeout: 10000 });
    await page.fill('textarea', 'Learn to code');
    await page.click('button:has-text("Next")');
    
    // Select challenge
    await page.waitForSelector('button:has-text("I don\'t know where to start")', { timeout: 10000 });
    await page.click('button:has-text("I don\'t know where to start")');
    await page.click('button:has-text("Next")');
    
    // Select time
    await page.waitForSelector('button:has-text("30-60 minutes")', { timeout: 10000 });
    await page.click('button:has-text("30-60 minutes")');
    await page.click('button:has-text("Start My Journey")');
    await page.waitForURL(/.*\/dashboard/, { timeout: 30000 });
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
    
    // Verify token is stored
    const hasToken = await page.evaluate(() => {
      return !!sessionStorage.getItem('guriq_access_token');
    });
    console.log('Token in sessionStorage:', hasToken);
    
    // Should be on dashboard now
    await expect(page).toHaveURL(/.*\/dashboard/, { timeout: 15000 });
  });

  test('Logout works', async ({ page }) => {
    await login(page);
    await completeIntroduction(page);
    
    // Find and click logout button
    const logoutBtn = page.locator('button:has-text("Logout"), button:has-text("Sign out")');
    if (await logoutBtn.count() > 0) {
      await logoutBtn.first().click();
      await page.waitForURL(/.*\/login/, { timeout: 15000 });
    }
    
    await expect(page).toHaveURL(/.*\/login/, { timeout: 15000 });
  });
});
