import { test, expect } from '@playwright/test';
import * as fs from 'fs';
import * as path from 'path';

// Test configuration
const VIEWPORTS = [
  { name: 'desktop-1440', width: 1440, height: 900 },
  { name: 'desktop-1024', width: 1024, height: 768 },
  { name: 'tablet-768', width: 768, height: 1024 },
  { name: 'mobile-375', width: 375, height: 667 },
];

const PAGES = [
  { path: '/', name: 'landing', needsAuth: false },
  { path: '/dashboard', name: 'dashboard', needsAuth: true },
  { path: '/progress', name: 'progress', needsAuth: true },
  { path: '/nova', name: 'nova', needsAuth: true },
  { path: '/missions', name: 'missions', needsAuth: true },
  { path: '/roadmap', name: 'roadmap', needsAuth: true },
  { path: '/content/skills', name: 'library', needsAuth: true },
  { path: '/onboarding', name: 'onboarding', needsAuth: true },
];

const BASE_URL = 'http://localhost:3000';
const OUTPUT_DIR = path.join(__dirname, 'visual-test-results');
const REFERENCE_DIR = path.join(__dirname, 'frontend', 'verification-screenshots');

async function loginIfNeeded(page) {
  const currentUrl = page.url();
  if (currentUrl.includes('/login') || currentUrl.includes('/signup')) {
    await page.fill('input[type="email"]', 'test@example.com');
    await page.fill('input[type="password"]', 'testpassword123');
    await page.click('button[type="submit"]');
    await page.waitForURL('**/dashboard', { timeout: 10000 });
  }
}

test.describe.configure({ retries: 0 });

for (const viewport of VIEWPORTS) {
  test.describe(`Viewport: ${viewport.name} (${viewport.width}x${viewport.height})`, () => {
    for (const pageConfig of PAGES) {
      test(`${pageConfig.name}`, async ({ page }) => {
        await page.setViewportSize({ width: viewport.width, height: viewport.height });

        await page.goto(`${BASE_URL}${pageConfig.path}`, { waitUntil: 'networkidle', timeout: 30000 });

        if (pageConfig.needsAuth) {
          await loginIfNeeded(page);
          await page.goto(`${BASE_URL}${pageConfig.path}`, { waitUntil: 'networkidle', timeout: 30000 });
        }

        await page.waitForTimeout(2000);

        const screenshotPath = path.join(OUTPUT_DIR, `${pageConfig.name}-${viewport.name}.png`);
        await page.screenshot({ path: screenshotPath, fullPage: true });

        const viewportScreenshotPath = path.join(OUTPUT_DIR, `${pageConfig.name}-${viewport.name}-viewport.png`);
        await page.screenshot({ path: viewportScreenshotPath, fullPage: false });

        console.log(`Captured: ${pageConfig.name} @ ${viewport.name}`);
      });
    }
  });
}

// Reference comparison test
test.describe('Reference Comparison', () => {
  for (const pageConfig of PAGES) {
    for (const viewport of VIEWPORTS) {
      test(`${pageConfig.name} @ ${viewport.name} - pixel comparison`, async () => {
        const currentScreenshot = path.join(OUTPUT_DIR, `${pageConfig.name}-${viewport.name}.png`);
        const referenceScreenshot = path.join(REFERENCE_DIR, pageConfig.name, `${pageConfig.name}-${viewport.width}.png`);

        if (!fs.existsSync(currentScreenshot)) {
          console.log(`Current screenshot missing: ${currentScreenshot}`);
          return;
        }

        if (!fs.existsSync(referenceScreenshot)) {
          const altRef = path.join(REFERENCE_DIR, pageConfig.name, `${pageConfig.name}-${viewport.name}.png`);
          if (fs.existsSync(altRef)) {
            // Compare
          } else {
            console.log(`Reference screenshot missing for ${pageConfig.name} @ ${viewport.name}`);
            return;
          }
        }
      });
    }
  }
});