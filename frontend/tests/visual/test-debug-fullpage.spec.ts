import { test, expect } from '@playwright/test';

test('debug full page capture', async ({ page }) => {
  await page.goto('http://localhost:3000/login', { waitUntil: 'load', timeout: 60000 });
  
  // Login
  await page.fill('input[type="email"]', 'visual-test@guriq.app');
  await page.fill('input[type="password"]', 'VisualTest123!');
  await page.click('button[type="submit"]');
  
  // Wait for redirect
  await page.waitForURL(/dashboard|onboarding|introduction/, { timeout: 15000 });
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
  
  // Check for content
  const missions = await page.locator('text=Build a REST API').count();
  console.log('Missions found:', missions);
  
  const phases = await page.locator('text=ML Foundations').count();
  console.log('Roadmap phases found:', phases);
  
  const growth = await page.locator('text=Growth Score').count();
  console.log('Growth Score found:', growth);
  
  // Check page height BEFORE scroll
  const heightBefore = await page.evaluate(() => document.body.scrollHeight);
  console.log('Height before scroll:', heightBefore);
  
  // Take viewport screenshot
  await page.screenshot({ path: 'debug-viewport.png', fullPage: false });
  
  // Now scroll
  await page.evaluate(async () => {
    await new Promise(resolve => {
      let totalHeight = 0;
      const distance = 200;
      const timer = setInterval(() => {
        const scrollHeight = document.body.scrollHeight;
        window.scrollBy(0, distance);
        totalHeight += distance;
        if (totalHeight >= scrollHeight) {
          clearInterval(timer);
          window.scrollTo(0, 0);
          resolve(null);
        }
      }, 50);
    });
  });
  
  // Check height AFTER scroll
  const heightAfter = await page.evaluate(() => document.body.scrollHeight);
  console.log('Height after scroll:', heightAfter);
  
  // Take full page screenshot
  await page.screenshot({ path: 'debug-fullpage.png', fullPage: true });
  
  // Check viewport screenshot
  const sharp = require('sharp');
  const meta1 = await sharp('debug-viewport.png').metadata();
  console.log('Viewport screenshot:', meta1.width, 'x', meta1.height);
  
  const meta2 = await sharp('debug-fullpage.png').metadata();
  console.log('Full page screenshot:', meta2.width, 'x', meta2.height);
});
