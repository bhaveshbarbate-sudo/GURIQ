import { test, expect, type Page } from '@playwright/test';
import * as fs from 'fs';
import * as path from 'path';

const OUTPUT_DIR = path.join(__dirname, '../../visual-test-results');
const VIEWPORTS = [
  { name: 'desktop-1440', width: 1275, height: 1650 },
  { name: 'desktop-1024', width: 1024, height: 768 },
  { name: 'tablet-768', width: 768, height: 1024 },
  { name: 'mobile-375', width: 375, height: 667 },
];

const PAGES = [
  { route: '/', name: 'landing' },
  { route: '/dashboard', name: 'dashboard', needsAuth: true },
  { route: '/progress', name: 'progress', needsAuth: true },
  { route: '/nova', name: 'nova', needsAuth: true },
  { route: '/missions', name: 'missions', needsAuth: true },
  { route: '/roadmap', name: 'roadmap', needsAuth: true },
  { route: '/content/skills', name: 'library', needsAuth: true },
  { route: '/onboarding', name: 'onboarding', needsAuth: true },
];

const BASE_URL = 'http://localhost:3000';

async function loginIfNeeded(page: Page) {
  const currentUrl = page.url();
  if (currentUrl.includes('/login') || currentUrl.includes('/signup') || currentUrl.includes('/onboarding') || currentUrl.includes('/introduction')) {
    try {
      // Fill login form
      await page.fill('input[type="email"]', 'visual-test@guriq.app');
      await page.fill('input[type="password"]', 'VisualTest123!');
      await page.click('button[type="submit"]');

      // Wait for redirect to dashboard (or introduction/onboarding)
      await page.waitForURL(/dashboard|onboarding|introduction/, { timeout: 15000 });
      await page.waitForTimeout(2000);

      // Complete introduction if needed
      if (page.url().includes('/introduction')) {
        console.log('Completing introduction...');
        await page.waitForTimeout(1000);
        const nextBtn = page.locator('button:has-text("Next"), button:has-text("Continue"), button:has-text("Start"), button:has-text("Finish"), button:has-text("Complete")').first();
        if (await nextBtn.isVisible({ timeout: 2000 })) {
          await nextBtn.click();
          await page.waitForURL('**/dashboard', { timeout: 15000 });
        }
      }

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
    } catch (e) {
      console.log('Login failed or not needed');
    }
  }
}

test.describe.configure({ retries: 0 });

for (const viewport of VIEWPORTS) {
  test.describe(`Viewport: ${viewport.name} (${viewport.width}x${viewport.height})`, () => {
    for (const pageConfig of PAGES) {
      test(`${pageConfig.name}`, async ({ page }) => {
        await page.setViewportSize({ width: viewport.width, height: viewport.height });

        // NO API MOCKS - use real backend

        await page.goto(`${BASE_URL}${pageConfig.route}`, { waitUntil: 'load', timeout: 60000 });

        if (pageConfig.needsAuth) {
          await loginIfNeeded(page);
          await page.goto(`${BASE_URL}${pageConfig.route}`, { waitUntil: 'load', timeout: 60000 });
        }

        // Wait for data to load from real backend
        await page.waitForTimeout(8000);

        // Scroll to capture full page content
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

        // Wait for any lazy-loaded content to render after scroll
        await page.waitForTimeout(2000);

        const outputDir = path.join(__dirname, '../../visual-test-results', viewport.name);
        if (!fs.existsSync(outputDir)) {
          fs.mkdirSync(outputDir, { recursive: true });
        }

        const screenshotPath = path.join(outputDir, `${pageConfig.name}-full.png`);
        await page.screenshot({ path: screenshotPath, fullPage: true });

        const viewportScreenshotPath = path.join(outputDir, `${pageConfig.name}-viewport.png`);
        await page.screenshot({ path: viewportScreenshotPath, fullPage: false });

        console.log(`Captured: ${pageConfig.name} @ ${viewport.name}`);
      });
    }
  });
}

test.describe('Landing page - no auth required', () => {
  test('landing page loads', async ({ page }) => {
    await page.goto('/');
    await page.waitForLoadState('load', { timeout: 60000 });
    await expect(page.locator('body')).toBeVisible();
  });
});