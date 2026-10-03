import { test, expect, Page } from '@playwright/test';

const BASE_URL = 'https://guriq-frontend.vercel.app';
const testEmail = 'testuser+prod123@gmail.com';
const testPassword = 'TestPass123!';

async function login(page: Page) {
  await page.goto(`${BASE_URL}/login`);
  await page.waitForSelector('input[name="email"], input[id="email"]', { timeout: 15000 });
  await page.fill('input[name="email"], input[id="email"]', testEmail);
  await page.fill('input[name="password"], input[id="password"]', testPassword);
  await page.click('button[type="submit"]:has-text("Sign in")');
  // Wait for navigation away from login
  await page.waitForURL(url => !url.pathname.includes('/login'), { timeout: 30000 });
}

test.describe('Production Authenticated Pages', () => {
  test('Login works and stores token', async ({ page }) => {
    await login(page);
    
    // Should no longer be on login page
    await expect(page).not.toHaveURL(/.*\/login/, { timeout: 15000 });
    
    // Check token is stored in sessionStorage
    const hasToken = await page.evaluate(() => {
      return !!sessionStorage.getItem('guriq_access_token');
    });
    console.log('Token in sessionStorage:', hasToken);
    expect(hasToken).toBe(true);
  });

  test('Can access protected pages after login', async ({ page }) => {
    await login(page);
    
    // Token should exist
    let hasToken = await page.evaluate(() => sessionStorage.getItem('guriq_access_token'));
    expect(hasToken).toBeTruthy();
    
    // Navigate to dashboard directly
    await page.goto(`${BASE_URL}/dashboard`);
    await page.waitForLoadState('networkidle');
    
    // Should not be redirected to login
    await expect(page).not.toHaveURL(/.*\/login/, { timeout: 15000 });
    
    // Token should still exist
    hasToken = await page.evaluate(() => sessionStorage.getItem('guriq_access_token'));
    expect(hasToken).toBeTruthy();
  });

  test('Session persists across navigation', async ({ page }) => {
    await login(page);
    
    // Check token exists
    let hasToken = await page.evaluate(() => sessionStorage.getItem('guriq_access_token'));
    expect(hasToken).toBeTruthy();
    
    // Navigate to missions page
    await page.goto(`${BASE_URL}/missions`);
    await page.waitForLoadState('networkidle');
    
    // Token should still exist
    hasToken = await page.evaluate(() => sessionStorage.getItem('guriq_access_token'));
    expect(hasToken).toBeTruthy();
    
    // Should not be redirected to login
    await expect(page).not.toHaveURL(/.*\/login/, { timeout: 15000 });
  });

  test('Logout clears session', async ({ page }) => {
    await login(page);
    
    // Check token exists
    let hasToken = await page.evaluate(() => sessionStorage.getItem('guriq_access_token'));
    expect(hasToken).toBeTruthy();
    
    // Navigate to dashboard
    await page.goto(`${BASE_URL}/dashboard`);
    await page.waitForLoadState('networkidle');
    
    // Click logout button
    const logoutBtn = page.locator('button:has-text("Log out"), button:has-text("Logout"), button:has-text("Sign out")');
    if (await logoutBtn.count() > 0) {
      await logoutBtn.first().click();
      // After logout, should redirect to login
      await page.waitForURL(url => url.pathname.includes('/login'), { timeout: 15000 });
    }
    
    await expect(page).toHaveURL(/.*\/login/, { timeout: 15000 });
    
    // Token should be cleared
    hasToken = await page.evaluate(() => sessionStorage.getItem('guriq_access_token'));
    console.log('Token after logout:', hasToken);
    // P0.6: this assertion had been relaxed from toBe(false) to toBeFalsy(),
    // which also passes for "" and undefined -- i.e. it no longer proved the
    // key was actually removed. Logout calls sessionStorage.removeItem(),
    // so getItem() must return exactly null. Restored to that stricter,
    // real property.
    expect(hasToken).toBeNull();
  });
});
