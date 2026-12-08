import { test, expect } from '@playwright/test';

test('debug login flow', async ({ page }) => {
  // Go to dashboard - this should redirect to login
  await page.goto('http://localhost:3000/dashboard', { waitUntil: 'load', timeout: 60000 });
  
  // Wait for any redirect to complete
  await page.waitForTimeout(2000);
  
  console.log('Current URL:', page.url());
  
  // Check if we're on login page
  const isLogin = page.url().includes('/login');
  console.log('Is on login page:', isLogin);
  
  if (!isLogin) {
    // Might be on onboarding or introduction
    if (page.url().includes('/onboarding') || page.url().includes('/introduction')) {
      console.log('On onboarding/introduction page');
      await page.waitForTimeout(1000);
      const nextBtn = page.locator('button:has-text("Continue"), button:has-text("Next"), button:has-text("Skip"), button:has-text("Start")').first();
      if (await nextBtn.isVisible({ timeout: 2000 })) {
        await nextBtn.click();
        await page.waitForURL('**/dashboard', { timeout: 10000 });
      }
    }
    // Go back to dashboard
    await page.goto('http://localhost:3000/dashboard', { waitUntil: 'load', timeout: 60000 });
    await page.waitForTimeout(2000);
    console.log('After redirect URL:', page.url());
  }
  
  // Check if we're on login page now
  if (page.url().includes('/login')) {
    console.log('Filling login form...');
    await page.fill('input[type="email"]', 'visual-test@guriq.app');
    await page.fill('input[type="password"]', 'VisualTest123!');
    await page.click('button[type="submit"]');
    
    // Wait for navigation
    await page.waitForURL(/dashboard|onboarding|introduction/, { timeout: 15000 });
    console.log('After login URL:', page.url());
    
    // Wait a bit more for data to load
    await page.waitForTimeout(3000);
    
    // Check if missions are visible
    const missions = await page.locator('text=Build a REST API').count();
    console.log('Missions found:', missions);
    
    // Check page height
    const height = await page.evaluate(() => document.body.scrollHeight);
    console.log('Page height:', height);
    
    // Take screenshot
    await page.screenshot({ path: 'debug-after-login.png', fullPage: true });
    
    const fs = require('fs');
    const sharp = require('sharp');
    const metadata = await sharp('debug-after-login.png').metadata();
    console.log('Screenshot dimensions:', metadata.width, 'x', metadata.height);
  }
  
  // Final check - go to dashboard
  await page.goto('http://localhost:3000/dashboard', { waitUntil: 'load', timeout: 60000 });
  await page.waitForTimeout(3000);
  
  const finalHeight = await page.evaluate(() => document.body.scrollHeight);
  console.log('Final page height:', finalHeight);
  
  const missions = await page.locator('text=Build a REST API').count();
  console.log('Missions found:', missions);
  
  // Take final screenshot
  await page.screenshot({ path: 'debug-final.png', fullPage: true });
  
  const fs = require('fs');
  const sharp = require('sharp');
  const metadata = await sharp('debug-final.png').metadata();
  console.log('Final screenshot dimensions:', metadata.width, 'x', metadata.height);
});
