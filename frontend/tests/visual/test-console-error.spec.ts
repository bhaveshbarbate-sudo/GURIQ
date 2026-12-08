import { test, expect } from '@playwright/test';

test('check console errors', async ({ page }) => {
  const errors: string[] = [];
  page.on('console', msg => {
    if (msg.type() === 'error') {
      errors.push(msg.text());
    }
  });
  
  const pageErrors: string[] = [];
  page.on('pageerror', error => {
    pageErrors.push(error.message);
  });
  
  await page.goto('http://localhost:3000/login', { waitUntil: 'load', timeout: 60000 });
  
  // Login
  await page.fill('input[type="email"]', 'visual-test@guriq.app');
  await page.fill('input[type="password"]', 'VisualTest123!');
  await page.click('button[type="submit"]');
  
  // Wait for redirect
  await page.waitForURL(/dashboard|onboarding|introduction/, { timeout: 15000 });
  console.log('After login URL:', page.url());
  await page.waitForTimeout(2000);
  
  // Complete onboarding if needed
  if (page.url().includes('/onboarding')) {
    console.log('Completing onboarding...');
    await page.waitForTimeout(1000);
    const nextBtn = page.locator('button:has-text("Continue"), button:has-text("Next"), button:has-text("Skip")').first();
    if (await nextBtn.isVisible({ timeout: 2000 })) {
      await nextBtn.click();
      await page.waitForURL('**/dashboard', { timeout: 10000 });
    }
  }
  
  if (page.url().includes('/introduction')) {
    console.log('Completing introduction...');
    await page.waitForTimeout(1000);
    const nextBtn = page.locator('button:has-text("Next"), button:has-text("Continue"), button:has-text("Start"), button:has-text("Finish"), button:has-text("Complete")').first();
    if (await nextBtn.isVisible({ timeout: 2000 })) {
      await nextBtn.click();
      await page.waitForURL('**/dashboard', { timeout: 15000 });
    }
  }
  
  // Now on dashboard
  await page.goto('http://localhost:3000/dashboard', { waitUntil: 'load', timeout: 60000 });
  await page.waitForTimeout(5000);
  
  console.log('Final URL:', page.url());
  
  console.log('Console errors:', errors);
  console.log('Page errors:', pageErrors);
  
  // Get page content
  const html = await page.content();
  if (html.includes('This page couldn')) {
    console.log('ERROR: Page shows Next.js error page');
  }
});
