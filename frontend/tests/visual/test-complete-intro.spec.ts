import { test, expect } from '@playwright/test';

test('complete introduction flow', async ({ page }) => {
  await page.goto('http://localhost:3000/dashboard', { waitUntil: 'load', timeout: 60000 });
  
  // Wait for redirect
  await page.waitForTimeout(2000);
  
  console.log('Current URL:', page.url());
  
  // If on login, login
  if (page.url().includes('/login')) {
    console.log('Logging in...');
    await page.fill('input[type="email"]', 'visual-test@guriq.app');
    await page.fill('input[type="password"]', 'VisualTest123!');
    await page.click('button[type="submit"]');
    await page.waitForURL(/dashboard|onboarding|introduction/, { timeout: 15000 });
    console.log('After login URL:', page.url());
    await page.waitForTimeout(2000);
  }
  
  // Handle introduction flow
  if (page.url().includes('/introduction')) {
    console.log('Completing introduction...');
    await page.waitForTimeout(1000);
    
    // Fill name
    const nameInput = page.locator('input[type="text"]').first();
    if (await nameInput.isVisible({ timeout: 2000 })) {
      await nameInput.fill('Alex Chen');
      console.log('Filled name');
    }
    
    // Click Next/Continue
    let nextBtn = page.locator('button:has-text("Next"), button:has-text("Continue"), button:has-text("Start")').first();
    if (await nextBtn.isVisible({ timeout: 2000 })) {
      await nextBtn.click();
      await page.waitForTimeout(1000);
      console.log('Clicked next after name');
    }
    
    // Select focus area
    const focusAreaBtn = page.locator('button:has-text("Studies"), button:has-text("Career"), button:has-text("Personal")').first();
    if (await focusAreaBtn.isVisible({ timeout: 2000 })) {
      await focusAreaBtn.click();
      console.log('Selected focus area');
    }
    
    nextBtn = page.locator('button:has-text("Next"), button:has-text("Continue")').first();
    if (await nextBtn.isVisible({ timeout: 2000 })) {
      await nextBtn.click();
      await page.waitForTimeout(1000);
      console.log('Clicked next after focus area');
    }
    
    // Enter goal
    const goalInput = page.locator('textarea').first();
    if (await goalInput.isVisible({ timeout: 2000 })) {
      await goalInput.fill('Become an AI Engineer at a top tech company');
      console.log('Filled goal');
    }
    
    nextBtn = page.locator('button:has-text("Next"), button:has-text("Continue")').first();
    if (await nextBtn.isVisible({ timeout: 2000 })) {
      await nextBtn.click();
      await page.waitForTimeout(1000);
      console.log('Clicked next after goal');
    }
    
    // Select challenge
    const challengeBtn = page.locator('button:has-text("don\'t know where to start"), button:has-text("time management"), button:has-text("motivation")').first();
    if (await challengeBtn.isVisible({ timeout: 2000 })) {
      await challengeBtn.click();
      console.log('Selected challenge');
    }
    
    nextBtn = page.locator('button:has-text("Next"), button:has-text("Continue")').first();
    if (await nextBtn.isVisible({ timeout: 2000 })) {
      await nextBtn.click();
      await page.waitForTimeout(1000);
      console.log('Clicked next after challenge');
    }
    
    // Select daily time
    const timeBtn = page.locator('button:has-text("30-60 minutes"), button:has-text("1-2 hours"), button:has-text("2+ hours")').first();
    if (await timeBtn.isVisible({ timeout: 2000 })) {
      await timeBtn.click();
      console.log('Selected daily time');
    }
    
    nextBtn = page.locator('button:has-text("Start My Journey"), button:has-text("Finish"), button:has-text("Complete")').first();
    if (await nextBtn.isVisible({ timeout: 2000 })) {
      await nextBtn.click();
      console.log('Clicked start journey');
      await page.waitForURL('**/dashboard', { timeout: 15000 });
    }
    
    console.log('Introduction completed, URL:', page.url());
    await page.waitForTimeout(3000);
  }
  
  // Now on dashboard - check content
  await page.goto('http://localhost:3000/dashboard', { waitUntil: 'load', timeout: 60000 });
  await page.waitForTimeout(5000);
  
  console.log('Final URL:', page.url());
  
  const missions = await page.locator('text=Build a REST API').count();
  console.log('Missions found:', missions);
  
  const height = await page.evaluate(() => document.body.scrollHeight);
  console.log('Page height:', height);
  
  // Take screenshot
  await page.screenshot({ path: 'debug-after-intro.png', fullPage: true });
  
  const fs = require('fs');
  const sharp = require('sharp');
  const metadata = await sharp('debug-after-intro.png').metadata();
  console.log('Screenshot dimensions:', metadata.width, 'x', metadata.height);
});
