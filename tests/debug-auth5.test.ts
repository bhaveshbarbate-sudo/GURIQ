import { test, expect } from '@playwright/test';

const BASE_URL = 'https://guriq-frontend.vercel.app';
const API_URL = 'https://guriq-backend-fixed.onrender.com';
const testEmail = 'testuser+prod123@gmail.com';
const testPassword = 'TestPass123!';

test('check actual cookie state', async ({ page }) => {
  // Login
  await page.goto(`${BASE_URL}/login`);
  await page.fill('input[name="email"], input[id="email"]', testEmail);
  await page.fill('input[name="password"], input[id="password"]', testPassword);
  await page.click('button[type="submit"]:has-text("Sign in")');
  await page.waitForURL(/.*\/introduction/);
  
  console.log('After login, URL:', page.url());
  
  // Check if browser has cookies (even HttpOnly ones are sent automatically)
  const canAccessProtected = await page.evaluate(async () => {
    // Try to call the API directly and check response
    try {
      const resp = await fetch(`${API_URL}/api/v1/users/me`, {
        credentials: 'include'
      });
      const data = await resp.json();
      return {
        status: resp.status,
        hasUser: !!data.id,
        userData: data
      };
    } catch (e) {
      return { error: e.message };
    }
  });
  
  console.log('API call result:', canAccessProtected);
  
  // Navigate to dashboard and check if redirected
  await page.goto(`${BASE_URL}/dashboard`);
  await page.waitForLoadState('networkidle');
  
  console.log('After dashboard nav, URL:', page.url());
  
  // Check if we're still authenticated
  const isOnDashboard = page.url().includes('/dashboard');
  console.log('Is on dashboard:', isOnDashboard);
  
  // If redirected to login, check what happened
  if (!isOnDashboard) {
    const errorInfo = await page.evaluate(() => {
      // Check for any error messages
      const errorEl = document.querySelector('[class*="error"]');
      return errorEl ? errorEl.textContent : 'no error element';
    });
    console.log('Error info:', errorInfo);
  }
});
