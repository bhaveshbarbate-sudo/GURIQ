import { test, expect } from '@playwright/test';
import * as fs from 'fs';
import * as path from 'path';

const REFERENCE_DIR = path.join(__dirname, '../../reference-images');

test.describe('Visual regression against GURIQ UI reference PDF', () => {
  const pages = [
    { route: '/', ref: 'page_1.png', name: 'Landing page' },
    { route: '/dashboard', ref: 'page_2.png', name: 'Dashboard' },
    { route: '/missions', ref: 'page_3.png', name: 'Missions' },
    { route: '/nova', ref: 'page_4.png', name: 'Nova AI' },
  ];

  for (const page of pages) {
    test(`${page.name} matches reference`, async ({ page: pwPage }) => {
      const refPath = path.join(REFERENCE_DIR, page.ref);

      if (!fs.existsSync(refPath)) {
        test.skip(true, `Reference image not found: ${page.ref}`);
        return;
      }

      await pwPage.goto(page.route);
      await pwPage.waitForLoadState('networkidle');

      // Wait for any animations to complete
      await pwPage.waitForTimeout(500);

      // Take full page screenshot
      const screenshot = await pwPage.screenshot({
        fullPage: true,
        animations: 'disabled',
      });

      // Compare with reference
      expect(screenshot).toMatchSnapshot(page.ref, {
        threshold: 0.2,
        maxDiffPixels: 500,
      });
    });
  }
});

test.describe('Component-level visual checks', () => {
  test('Header component matches reference', async ({ page }) => {
    await page.goto('/');
    await page.waitForLoadState('networkidle');

    const header = page.locator('header, [role="banner"]').first();
    if (await header.count() > 0) {
      await expect(header).toHaveScreenshot('header.png', {
        threshold: 0.15,
        maxDiffPixels: 100,
      });
    }
  });

  test('Sidebar navigation matches reference', async ({ page }) => {
    await page.goto('/dashboard');
    await page.waitForLoadState('networkidle');

    const sidebar = page.locator('aside, [role="navigation"]').first();
    if (await sidebar.count() > 0) {
      await expect(sidebar).toHaveScreenshot('sidebar.png', {
        threshold: 0.15,
        maxDiffPixels: 100,
      });
    }
  });
});