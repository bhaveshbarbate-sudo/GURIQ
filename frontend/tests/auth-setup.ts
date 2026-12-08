import { test, expect, Page } from '@playwright/test';

const BASE_URL = process.env.PLAYWRIGHT_BASE_URL || 'http://localhost:3000';

async function waitForNetworkIdle(page: Page, timeout = 15000) {
  await page.waitForLoadState('networkidle', { timeout });
}

test.describe('Auth Setup', () => {
  test('create authenticated storage state', async ({ page }) => {
    const uniqueEmail = `phase21-test-${Date.now()}@example.com`;
    const password = 'TestPass123!';
    const fullName = 'Phase 2.1 Test';

    // Signup
    await page.goto(`${BASE_URL}/signup`);
    await waitForNetworkIdle(page);

    await page.fill('input[name="fullName"], input[id="fullName"]', fullName);
    await page.fill('input[name="email"], input[id="email"]', uniqueEmail);
    await page.fill('input[name="password"], input[id="password"]', password);
    await page.click('button[type="submit"]:has-text("Create account")');
    await waitForNetworkIdle(page);

    // Wait for redirect to introduction or onboarding
    await page.waitForURL(/.*\/(introduction|onboarding)/, { timeout: 15000 });

    // Complete introduction if present
    if (page.url().includes('introduction')) {
      // Fill intro form
      await page.fill('input[type="text"]', 'Test User');
      await page.click('button:has-text("Next")');
      await page.click('button:has-text("Studies")');
      await page.click('button:has-text("Next")');
      await page.fill('textarea', 'Test goal for Phase 2.1 validation');
      await page.click('button:has-text("Next")');
      await page.click('button:has-text("I don\'t know where to start")');
      await page.click('button:has-text("Next")');
      await page.click('button:has-text("30-60 minutes")');
      await page.click('button:has-text("Start My Journey")');
      await waitForNetworkIdle(page);
    }

    // Complete onboarding if present
    await page.waitForURL(/.*\/(dashboard|onboarding)/, { timeout: 15000 });
    if (page.url().includes('onboarding')) {
      // Try to complete onboarding
      await page.waitForTimeout(1000);
      const nextBtn = page.locator('button:has-text("Continue"), button:has-text("Next"), button:has-text("Skip")').first();
      if (await nextBtn.isVisible({ timeout: 2000 })) {
        const isEnabled = await nextBtn.isEnabled();
        if (isEnabled) {
          await nextBtn.click();
          await waitForNetworkIdle(page);
        }
      }
    }

    // Wait for dashboard
    await page.waitForURL(BASE_URL + '/dashboard', { timeout: 15000 });
    await waitForNetworkIdle(page);

    // Save storage state (includes sessionStorage with access token)
    await page.context().storageState({ path: 'tests/auth-state.json' });
    console.log('Auth state saved to tests/auth-state.json');
  });
});
