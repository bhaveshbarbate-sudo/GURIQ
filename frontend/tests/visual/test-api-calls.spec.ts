import { test, expect } from '@playwright/test';

test('check API calls in network', async ({ page }) => {
  // Track network requests
  const apiCalls: string[] = [];
  page.on('response', response => {
    if (response.url().includes('/api/v1/')) {
      apiCalls.push(`${response.status()} ${response.url()}`);
    }
  });
  
  await page.goto('http://localhost:3000/login', { waitUntil: 'load', timeout: 60000 });
  
  // Login
  await page.fill('input[type="email"]', 'visual-test@guriq.app');
  await page.fill('input[type="password"]', 'VisualTest123!');
  await page.click('button[type="submit"]');
  
  await page.waitForURL(/dashboard|onboarding|introduction/, { timeout: 15000 });
  console.log('After login URL:', page.url());
  await page.waitForTimeout(2000);
  
  // Complete onboarding if needed
  if (page.url().includes('/onboarding')) {
    console.log('Skipping onboarding...');
    await page.waitForTimeout(1000);
    const nextBtn = page.locator('button:has-text("Continue"), button:has-text("Next"), button:has-text("Skip")').first();
    if (await nextBtn.isVisible({ timeout: 2000 })) {
      await nextBtn.click();
      await page.waitForURL('**/dashboard', { timeout: 10000 });
    }
  }
  
  await page.goto('http://localhost:3000/dashboard', { waitUntil: 'load', timeout: 60000 });
  await page.waitForTimeout(5000);
  
  console.log('API calls made:');
  apiCalls.forEach(call => console.log('  ', call));
  
  // Check for missions
  const missions = await page.locator('text=Build a REST API').count();
  console.log('Missions found:', missions);
});
