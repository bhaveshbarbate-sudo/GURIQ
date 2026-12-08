import { test, expect } from '@playwright/test';

test('debug scroll behavior', async ({ page }) => {
  await page.goto('http://localhost:3000/login', { waitUntil: 'load', timeout: 60000 });
  
  // Login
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
  await page.waitForTimeout(5000);
  
  // Check scroll container
  const scrollInfo = await page.evaluate(() => {
    return {
      bodyScrollHeight: document.body.scrollHeight,
      bodyClientHeight: document.body.clientHeight,
      htmlScrollHeight: document.documentElement.scrollHeight,
      htmlClientHeight: document.documentElement.clientHeight,
      windowInnerHeight: window.innerHeight,
      bodyOverflow: getComputedStyle(document.body).overflow,
      htmlOverflow: getComputedStyle(document.documentElement).overflow,
      mainScrollHeight: document.querySelector('main')?.scrollHeight || 0,
      mainClientHeight: document.querySelector('main')?.clientHeight || 0,
      divCount: document.querySelectorAll('div').length,
    };
  });
  console.log('Scroll info:', JSON.stringify(scrollInfo, null, 2));
  
  // Check for scrolling containers
  const containers = await page.evaluate(() => {
    const results = [];
    document.querySelectorAll('div, section, main').forEach(el => {
      const style = getComputedStyle(el);
      if (style.overflow === 'auto' || style.overflow === 'scroll' || style.overflowY === 'auto' || style.overflowY === 'scroll') {
        results.push({
          tag: el.tagName,
          class: el.className,
          id: el.id,
          scrollHeight: el.scrollHeight,
          clientHeight: el.clientHeight,
          overflow: style.overflow,
          overflowY: style.overflowY,
        });
      }
    });
    return results;
  });
  console.log('Scrolling containers:', JSON.stringify(containers, null, 2));
});
