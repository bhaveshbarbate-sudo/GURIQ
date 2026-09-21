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

test('debug auth flow with details', async ({ page }) => {
  const apiCalls: Array<{method: string, url: string, status: number}> = [];
  
  page.on('request', req => {
    if (req.url().includes('/api/')) {
      apiCalls.push({ method: req.method(), url: req.url(), status: 0 });
    }
  });
  
  page.on('response', async resp => {
    if (resp.url().includes('/api/')) {
      const call = apiCalls.find(c => c.url === resp.url() && c.status === 0);
      if (call) call.status = resp.status();
    }
  });
  
  console.log('=== STARTING LOGIN ===');
  await login(page);
  
  console.log('URL after login:', page.url());
  console.log('Storage:', await page.evaluate(() => ({
    sessionKeys: Object.keys(sessionStorage),
    token: sessionStorage.getItem('guriq_access_token')?.substring(0, 30),
    cookies: document.cookie
  })));
  
  console.log('API calls made:', apiCalls.map(c => `${c.method} ${c.url.split('/api/')[1]} -> ${c.status}`).join('\n  '));
  
  // Check if we're authenticated
  const authStatus = await page.evaluate(() => {
    const el = document.querySelector('[class*="sidebar"]') || document.querySelector('[class*="nav"]');
    return {
      hasSidebar: !!el,
      url: window.location.href,
      tokenInMemory: typeof window.guriqToken !== 'undefined' ? 'yes' : 'no'
    };
  });
  console.log('Auth status:', authStatus);
  
  // Now navigate to dashboard
  console.log('\n=== NAVIGATING TO DASHBOARD ===');
  await page.goto(`${BASE_URL}/dashboard`);
  await waitForNetworkIdle(page);
  
  console.log('URL after dashboard nav:', page.url());
  console.log('Storage after nav:', await page.evaluate(() => ({
    sessionKeys: Object.keys(sessionStorage),
    token: sessionStorage.getItem('guriq_access_token')?.substring(0, 30),
    cookies: document.cookie.substring(0, 100)
  })));
  console.log('API calls after nav:', apiCalls.filter(c => c.url.includes('/dashboard') || c.url.includes('/users/me') || c.url.includes('/refresh')).map(c => `${c.method} ${c.url.split('/api/')[1]} -> ${c.status}`).join('\n  '));
});
