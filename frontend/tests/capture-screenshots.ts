import { test, expect, Page } from '@playwright/test';

const BASE_URL = process.env.PLAYWRIGHT_BASE_URL || 'http://localhost:3005';

const SCREENS = [
  { route: '/dashboard', name: 'dashboard' },
  { route: '/roadmap', name: 'roadmap' },
  { route: '/missions', name: 'missions' },
  { route: '/progress', name: 'progress' },
  { route: '/achievements', name: 'achievements' },
  { route: '/content/skills', name: 'library' },
];

const VIEWPORTS = [
  { width: 1440, height: 900, suffix: '1440' },
  { width: 1280, height: 800, suffix: '1280' },
  { width: 768, height: 1024, suffix: '768' },
  { width: 390, height: 844, suffix: '390' },
];

async function waitForNetworkIdle(page: Page, timeout = 15000) {
  await page.waitForLoadState('networkidle', { timeout });
}

test.describe('Screenshot Capture', () => {
  for (const screen of SCREENS) {
    test.describe(`${screen.name} screenshots`, () => {
      for (const viewport of VIEWPORTS) {
        test(`${screen.name}-${viewport.suffix}`, async ({ page }) => {
          await page.setViewportSize({ width: viewport.width, height: viewport.height });
          await page.goto(`${BASE_URL}${screen.route}`);
          await waitForNetworkIdle(page);
          
          // Wait for content to load
          await page.waitForTimeout(2000);
          
          await page.screenshot({ 
            path: `screenshots/phase21/${screen.name}/${screen.name}-${viewport.suffix}.png`, 
            fullPage: true 
          });
        });
      }
    });
  }
});
