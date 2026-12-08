import { test, expect } from '@playwright/test';

test('direct dashboard access after login', async ({ page }) => {
  // First login via the API to set cookies
  await page.goto('http://localhost:3000/login', { waitUntil: 'load', timeout: 60000 });
  
  // Fill login form
  await page.fill('input[type="email"]', 'visual-test@guriq.app');
  await page.fill('input[type="password"]', 'VisualTest123!');
  await page.click('button[type="submit"]');
  
  // Wait for redirect to dashboard (or introduction)
  await page.waitForURL(/dashboard|onboarding|introduction/, { timeout: 15000 });
  console.log('After login URL:', page.url());
  await page.waitForTimeout(2000);
  
  // If on introduction, complete it
  if (page.url().includes('/introduction')) {
    console.log('Completing introduction...');
    await page.waitForTimeout(1000);
    
    const nameInput = page.locator('input[type="text"]').first();
    if (await nameInput.isVisible({ timeout: 2000 })) {
      await nameInput.fill('Alex Chen');
    }
    
    let nextBtn = page.locator('button:has-text("Next"), button:has-text("Continue"), button:has-text("Start")').first();
    if (await nextBtn.isVisible({ timeout: 2000 })) {
      await nextBtn.click();
      await page.waitForTimeout(1000);
    }
    
    const focusAreaBtn = page.locator('button:has-text("Studies"), button:has-text("Career"), button:has-text("Personal")').first();
    if (await focusAreaBtn.isVisible({ timeout: 2000 })) {
      await focusAreaBtn.click();
    }
    
    nextBtn = page.locator('button:has-text("Next"), button:has-text("Continue")').first();
    if (await nextBtn.isVisible({ timeout: 2000 })) {
      await nextBtn.click();
      await page.waitForTimeout(1000);
    }
    
    const goalInput = page.locator('textarea').first();
    if (await goalInput.isVisible({ timeout: 2000 })) {
      await goalInput.fill('Become an AI Engineer at a top tech company');
    }
    
    nextBtn = page.locator('button:has-text("Next"), button:has-text("Continue")').first();
    if (await nextBtn.isVisible({ timeout: 2000 })) {
      await nextBtn.click();
      await page.waitForTimeout(1000);
    }
    
    const challengeBtn = page.locator('button:has-text("don\'t know where to start"), button:has-text("time management"), button:has-text("motivation")').first();
    if (await challengeBtn.isVisible({ timeout: 2000 })) {
      await challengeBtn.click();
    }
    
    nextBtn = page.locator('button:has-text("Next"), button:has-text("Continue")').first();
    if (await nextBtn.isVisible({ timeout: 2000 })) {
      await nextBtn.click();
      await page.waitForTimeout(1000);
    }
    
    const timeBtn = page.locator('button:has-text("30-60 minutes"), button:has-text("1-2 hours"), button:has-text("2+ hours")').first();
    if (await timeBtn.isVisible({ timeout: 2000 })) {
      await timeBtn.click();
    }
    
    nextBtn = page.locator('button:has-text("Start My Journey"), button:has-text("Finish"), button:has-text("Complete")').first();
    if (await nextBtn.isVisible({ timeout: 2000 })) {
      await nextBtn.click();
      await page.waitForURL('**/dashboard', { timeout: 15000 });
    }
    
    console.log('Introduction completed, URL:', page.url());
    await page.waitForTimeout(3000);
  }
  
  // If on onboarding, skip it
  if (page.url().includes('/onboarding')) {
    console.log('Skipping onboarding...');
    await page.waitForTimeout(1000);
    const nextBtn = page.locator('button:has-text("Continue"), button:has-text("Next"), button:has-text("Skip")').first();
    if (await nextBtn.isVisible({ timeout: 2000 })) {
      await nextBtn.click();
      await page.waitForURL('**/dashboard', { timeout: 10000 });
    }
  }
  
  // Now go to dashboard
  await page.goto('http://localhost:3000/dashboard', { waitUntil: 'load', timeout: 60000 });
  await page.waitForTimeout(5000);
  
  console.log('Final URL:', page.url());
  
  // Check for missions
  const missions = await page.locator('text=Build a REST API').count();
  console.log('Missions found:', missions);
  
  // Check for roadmap phases
  const phases = await page.locator('text=ML Foundations').count();
  console.log('Roadmap phases found:', phases);
  
  // Check for growth score
  const progress = await page.locator('text=Growth Score').count();
  console.log('Growth Score found:', progress);
  
  // Check page height
  const height = await page.evaluate(() => document.body.scrollHeight);
  console.log('Page height:', height);
  
  // Take screenshot
  await page.screenshot({ path: 'debug-final-dashboard.png', fullPage: true });
  
  const fs = require('fs');
  const sharp = require('sharp');
  const metadata = await sharp('debug-final-dashboard.png').metadata();
  console.log('Screenshot dimensions:', metadata.width, 'x', metadata.height);
});
