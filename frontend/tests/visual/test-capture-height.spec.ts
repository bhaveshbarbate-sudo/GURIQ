import { test, expect } from '@playwright/test';

test('test full page capture with larger viewport', async ({ page }) => {
  // Set a larger viewport height
  await page.setViewportSize({ width: 1275, height: 1650 });
  
  await page.goto('http://localhost:3000/login', { waitUntil: 'load', timeout: 60000 });
  
  await page.fill('input[type="email"]', 'visual-test@guriq.app');
  await page.fill('input[type="password"]', 'VisualTest123!');
  await page.click('button[type="submit"]');
  
  await page.waitForURL(/dashboard|onboarding|introduction/, { timeout: 15000 });
  await page.waitForTimeout(2000);
  
  if (page.url().includes('/onboarding')) {
    const nextBtn = page.locator('button:has-text("Continue"), button:has-text("Next"), button:has-text("Skip")').first();
    if (await nextBtn.isVisible({ timeout: 2000 })) {
      await nextBtn.click();
      await page.waitForURL('**/dashboard', { timeout: 10000 });
    }
  }
  
  if (page.url().includes('/introduction')) {
    const nextBtn = page.locator('button:has-text("Next"), button:has-text("Continue"), button:has-text("Start"), button:has-text("Finish"), button:has-text("Complete")').first();
    if (await nextBtn.isVisible({ timeout: 2000 })) {
      await nextBtn.click();
      await page.waitForURL('**/dashboard', { timeout: 15000 });
    }
  }
  
  await page.goto('http://localhost:3000/dashboard', { waitUntil: 'load', timeout: 60000 });
  await page.waitForTimeout(8000);
  
  // Check scroll height
  const heightBefore = await page.evaluate(() => document.body.scrollHeight);
  console.log('Height before scroll:', heightBefore);
  
  // Scroll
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
  
  await page.waitForTimeout(2000);
  
  const finalHeight = await page.evaluate(() => document.body.scrollHeight);
  console.log('Final height:', finalHeight);
  
  // Take full page screenshot
  await page.screenshot({ path: 'test-large-viewport.png', fullPage: true });
  
  const sharp = require('sharp');
  const metadata = await sharp('test-large-viewport.png').metadata();
  console.log('Screenshot with large viewport:', metadata.width, 'x', metadata.height);
});
