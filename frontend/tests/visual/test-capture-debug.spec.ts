import { test, expect } from '@playwright/test';

test('debug full page capture', async ({ page }) => {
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
  
  // Check final scroll height
  const finalHeight = await page.evaluate(() => document.body.scrollHeight);
  console.log('Final body scrollHeight:', finalHeight);
  
  // Take viewport screenshot
  await page.screenshot({ path: 'debug-viewport.png', fullPage: false });
  const sharp = require('sharp');
  const meta1 = await sharp('debug-viewport.png').metadata();
  console.log('Viewport:', meta1.width, 'x', meta1.height);
  
  // Take full page screenshot with explicit options
  await page.screenshot({ path: 'debug-fullpage1.png', fullPage: true });
  const meta2 = await sharp('debug-fullpage1.png').metadata();
  console.log('Full page 1:', meta2.width, 'x', meta2.height);
  
  // Try with clip
  const viewport = page.viewportSize();
  const clip = { x: 0, y: 0, width: viewport?.width || 1440, height: finalHeight || 1461 };
  await page.screenshot({ path: 'debug-fullpage2.png', clip });
  const meta3 = await sharp('debug-fullpage2.png').metadata();
  console.log('Full page with clip:', meta3.width, 'x', meta3.height);
  
  // Try using CDP to capture full page
  const cdp = await page.context().newCDPSession(page);
  const screenshot = await cdp.send('Page.captureScreenshot', {
    format: 'png',
    captureBeyondViewport: true,
    fromSurface: true
  });
  require('fs').writeFileSync('debug-cdp.png', Buffer.from(screenshot.data, 'base64'));
  const meta4 = await sharp('debug-cdp.png').metadata();
  console.log('CDP screenshot:', meta4.width, 'x', meta4.height);
});
