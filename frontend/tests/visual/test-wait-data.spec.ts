import { test, expect } from '@playwright/test';

test('wait for dashboard data', async ({ page }) => {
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
    // ... complete intro steps
    const nextBtn = page.locator('button:has-text("Next"), button:has-text("Continue"), button:has-text("Start"), button:has-text("Finish"), button:has-text("Complete")').first();
    if (await nextBtn.isVisible({ timeout: 2000 })) {
      await nextBtn.click();
      await page.waitForURL('**/dashboard', { timeout: 15000 });
    }
  }
  
  // Now on dashboard
  await page.goto('http://localhost:3000/dashboard', { waitUntil: 'load', timeout: 60000 });
  console.log('On dashboard, waiting for data...');
  
  // Wait for missions to appear (they should be there from API)
  await page.waitForSelector('text=Build a REST API', { timeout: 15000 });
  console.log('Missions found!');
  
  // Wait for roadmap phases
  await page.waitForSelector('text=ML Foundations', { timeout: 15000 });
  console.log('Roadmap phases found!');
  
  // Wait for growth score
  await page.waitForSelector('text=Growth Score', { timeout: 15000 });
  console.log('Growth Score found!');
  
  // Wait a bit more for full render
  await page.waitForTimeout(3000);
  
  // Check page height
  const height = await page.evaluate(() => document.body.scrollHeight);
  console.log('Page height:', height);
  
  // Take full page screenshot
  await page.screenshot({ path: 'test-full-dashboard.png', fullPage: true });
  
  const fs = require('fs');
  const sharp = require('sharp');
  const metadata = await sharp('test-full-dashboard.png').metadata();
  console.log('Full page screenshot:', metadata.width, 'x', metadata.height);
});
