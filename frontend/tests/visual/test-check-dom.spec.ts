import { test, expect } from '@playwright/test';

test('check DOM content', async ({ page }) => {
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
  
  // Get all text content
  const allText = await page.locator('body').innerText();
  console.log('=== PAGE TEXT (first 5000 chars) ===');
  console.log(allText.substring(0, 5000));
  
  // Check for specific elements
  const missions = await page.locator('text=Build a REST API').count();
  console.log('Missions found:', missions);
  
  // Try finding by partial text
  const restApi = await page.locator('text=REST API').count();
  console.log('REST API found:', restApi);
  
  const nodejs = await page.locator('text=Node.js').count();
  console.log('Node.js found:', nodejs);
  
  // Check for any mission cards
  const missionCards = await page.locator('[class*="mission"]').count();
  console.log('Mission cards found:', missionCards);
  
  // Check for any card elements
  const cards = await page.locator('.card-elevated, .card').count();
  console.log('Cards found:', cards);
  
  // Check for roadmap
  const mlFoundations = await page.locator('text=ML Foundations').count();
  console.log('ML Foundations found:', mlFoundations);
  
  // Check for growth score
  const growthScore = await page.locator('text=Growth Score').count();
  console.log('Growth Score found:', growthScore);
  
  // Get page HTML
  const html = await page.content();
  console.log('=== PAGE HTML (first 5000 chars) ===');
  console.log(html.substring(0, 5000));
});
