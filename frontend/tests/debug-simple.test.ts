import { test, expect } from '@playwright/test';

// P0.6: was `frontend-l8kzfzgmt-guriq.vercel.app`, an obsolete per-deployment
// slug that now returns HTTP 410 Gone. Uses the canonical project alias.
const BASE_URL = process.env.PLAYWRIGHT_BASE_URL || 'https://guriq-frontend.vercel.app';
const API_URL = 'https://guriq-backend-fixed.onrender.com';
const testEmail = 'testuser+prod123@gmail.com';
const testPassword = 'TestPass123!';

test('simple auth test', async ({ page }) => {
  // Go to login page
  await page.goto(`${BASE_URL}/login`);
  await page.waitForLoadState('domcontentloaded');
  
  // Check page loaded
  console.log('Page URL:', page.url());
  console.log('Page title:', await page.title());
  
  // Check if login form exists
  const hasLoginForm = await page.locator('input[name="email"], input[id="email"]').count();
  console.log('Has login form:', hasLoginForm > 0);
  
  // Fill credentials
  await page.fill('input[name="email"], input[id="email"]', testEmail);
  await page.fill('input[name="password"], input[id="password"]', testPassword);
  
  // Submit
  await page.click('button[type="submit"]:has-text("Sign in")');
  
  // Wait for navigation
  await page.waitForURL(/.*\/introduction|.*\/dashboard/, { timeout: 30000 });
  
  console.log('After login URL:', page.url());
  
  // Check storage
  const storage = await page.evaluate(() => ({
    sessionKeys: Object.keys(sessionStorage),
    tokenExists: !!sessionStorage.getItem('guriq_access_token')
  }));
  console.log('Storage:', storage);
  
  // Try navigating to dashboard
  await page.goto(`${BASE_URL}/dashboard`);
  await page.waitForLoadState('domcontentloaded');
  
  console.log('After dashboard nav URL:', page.url());
  console.log('Is on dashboard:', !page.url().includes('/login'));
});
