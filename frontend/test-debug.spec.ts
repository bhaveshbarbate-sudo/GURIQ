import { test, expect } from '@playwright/test';

test('debug dashboard content', async ({ page }) => {
  await page.goto('http://localhost:3000/dashboard', { waitUntil: 'load', timeout: 60000 });
  
  // Login
  await page.fill('input[type="email"]', 'visual-test@guriq.app');
  await page.fill('input[type="password"]', 'VisualTest123!');
  await page.click('button[type="submit"]');
  await page.waitForURL('**/dashboard', { timeout: 10000 });
  await page.goto('http://localhost:3000/dashboard', { waitUntil: 'load', timeout: 60000 });
  
  // Wait for data to load
  await page.waitForTimeout(5000);
  
  // Check page height
  const height = await page.evaluate(() => document.body.scrollHeight);
  console.log('Page scrollHeight:', height);
  
  // Check if missions are rendered
  const missions = await page.locator('text=Build a REST API').count();
  console.log('Missions found:', missions);
  
  // Check if roadmap phases are rendered
  const phases = await page.locator('text=ML Foundations').count();
  console.log('Roadmap phases found:', phases);
  
  // Check progress
  const progress = await page.locator('text=Growth Score').count();
  console.log('Growth Score found:', progress);
  
  // Take screenshot
  await page.screenshot({ path: 'debug-dashboard.png', fullPage: true });
  
  // Check image dimensions
  const fs = require('fs');
  const sharp = require('sharp');
  const metadata = await sharp('debug-dashboard.png').metadata();
  console.log('Screenshot dimensions:', metadata.width, 'x', metadata.height);
});
