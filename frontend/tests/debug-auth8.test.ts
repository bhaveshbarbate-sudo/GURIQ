import { test, expect } from '@playwright/test';

const BASE_URL = 'https://frontend-l8kzfzgmt-guriq.vercel.app';
const API_URL = 'https://guriq-backend-fixed.onrender.com';
const testEmail = 'testuser+prod123@gmail.com';
const testPassword = 'TestPass123!';

test('debug full flow with intro completion', async ({ page }) => {
  const requests: string[] = [];
  const responses: Array<{status: number, url: string}> = [];
  
  page.on('request', req => {
    if (req.url().includes('/api/')) {
      requests.push(`${req.method()} ${req.url()}`);
    }
  });
  
  page.on('response', async resp => {
    if (resp.url().includes('/api/')) {
      responses.push({ status: resp.status(), url: resp.url() });
    }
  });
  
  // Login
  await page.goto(`${BASE_URL}/login`);
  await page.waitForLoadState('networkidle');
  await page.fill('input[name="email"], input[id="email"]', testEmail);
  await page.fill('input[name="password"], input[id="password"]', testPassword);
  await page.click('button[type="submit"]:has-text("Sign in")');
  await page.waitForURL(/.*\/introduction/, { timeout: 30000 });
  
  console.log('\n=== AFTER LOGIN ===');
  console.log('URL:', page.url());
  console.log('Requests:', requests.slice(-3));
  
  // Check sessionStorage
  const storageCheck = await page.evaluate(() => {
    return {
      sessionKeys: Object.keys(sessionStorage),
      token: sessionStorage.getItem('guriq_access_token')?.substring(0, 50)
    };
  });
  console.log('Storage:', storageCheck);
  
  // Fill introduction form
  await page.fill('input[placeholder*="Alex"], input[placeholder*="call you"]', 'Test User');
  await page.click('button:has-text("Next")');
  
  // Select focus area
  await page.waitForURL(/.*\/introduction/);
  await page.click('button:has-text("Career/Skills")');
  await page.click('button:has-text("Next")');
  
  // Fill goal
  await page.waitForURL(/.*\/introduction/);
  await page.fill('textarea', 'Learn to code');
  await page.click('button:has-text("Next")');
  
  // Select challenge
  await page.waitForURL(/.*\/introduction/);
  await page.click('button:has-text("I don\'t know where to start")');
  await page.click('button:has-text("Next")');
  
  // Select time
  await page.waitForURL(/.*\/introduction/);
  await page.click('button:has-text("30-60 minutes")');
  await page.click('button:has-text("Start My Journey")');
  
  console.log('\n=== AFTER INTRO ===');
  console.log('URL:', page.url());
  console.log('Requests:', requests.slice(-5));
  
  // Check storage again
  const storageCheck2 = await page.evaluate(() => {
    return {
      sessionKeys: Object.keys(sessionStorage),
      token: sessionStorage.getItem('guriq_access_token')?.substring(0, 50)
    };
  });
  console.log('Storage after intro:', storageCheck2);
  
  // Check if we got redirected
  if (page.url().includes('/login')) {
    console.log('REDIRECTED TO LOGIN - AUTH LOST!');
    const pageText = await page.textContent('body');
    console.log('Page text:', pageText.substring(0, 200));
  } else {
    console.log('Still authenticated!');
  }
});
