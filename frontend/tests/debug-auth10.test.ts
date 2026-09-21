import { test, expect } from '@playwright/test';

const BASE_URL = 'https://frontend-j3h6p14rr-guriq.vercel.app';
const API_URL = 'https://guriq-backend-fixed.onrender.com';
const testEmail = 'testuser+prod123@gmail.com';
const testPassword = 'TestPass123!';

test('debug auth with logging v2', async ({ page }) => {
  const apiCalls: string[] = [];
  
  page.on('request', req => {
    if (req.url().includes('/api/')) {
      apiCalls.push(`${req.method()} ${req.url()}`);
    }
  });
  
  page.on('response', async resp => {
    if (resp.url().includes('/api/')) {
      const status = resp.status();
      let body = '';
      try { body = await resp.text().catch(() => ''); } catch {}
      console.log(`[RESP] ${status} ${resp.url()}`);
      if (body && body.length < 500) {
        console.log(`     Body: ${body}`);
      }
    }
  });
  
  // Login
  console.log('\n=== LOGIN ===');
  await page.goto(`${BASE_URL}/login`);
  await page.waitForLoadState('networkidle');
  
  console.log('Storage before login:', await page.evaluate(() => ({
    session: Object.keys(sessionStorage),
    token: sessionStorage.getItem('guriq_access_token')?.substring(0, 30)
  })));
  
  await page.fill('input[name="email"], input[id="email"]', testEmail);
  await page.fill('input[name="password"], input[id="password"]', testPassword);
  await page.click('button[type="submit"]:has-text("Sign in")');
  await page.waitForURL(/.*\/introduction/, { timeout: 30000 });
  
  console.log('\n=== AFTER LOGIN ===');
  console.log('URL:', page.url());
  console.log('API calls:', apiCalls.slice(-5));
  console.log('Storage after login:', await page.evaluate(() => ({
    session: Object.keys(sessionStorage),
    token: sessionStorage.getItem('guriq_access_token')?.substring(0, 30)
  })));
  
  // Fill introduction
  console.log('\n=== FILLING INTRODUCTION ===');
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
  
  console.log('Storage before submit:', await page.evaluate(() => ({
    session: Object.keys(sessionStorage),
    token: sessionStorage.getItem('guriq_access_token')?.substring(0, 30)
  })));
  
  await page.click('button:has-text("Start My Journey")');
  await page.waitForLoadState('networkidle', { timeout: 30000 });
  
  console.log('\n=== AFTER SUBMIT ===');
  console.log('URL:', page.url());
  console.log('API calls after submit:', apiCalls.slice(-5));
  console.log('Storage after submit:', await page.evaluate(() => ({
    session: Object.keys(sessionStorage),
    token: sessionStorage.getItem('guriq_access_token')?.substring(0, 30)
  })));
  
  // Try to go to dashboard
  console.log('\n=== NAVIGATE TO DASHBOARD ===');
  await page.goto(`${BASE_URL}/dashboard`);
  await page.waitForLoadState('networkidle');
  
  console.log('Final URL:', page.url());
  console.log('Total API calls:', apiCalls.length);
  console.log('Is authenticated:', !page.url().includes('/login'));
});
