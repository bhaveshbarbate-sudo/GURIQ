/**
 * Playwright E2E tests for Progress/XP/Achievements pages.
 *
 * These tests verify the core user-facing growth system works correctly
 * in the browser, not just that pages load.
 */

import { test, expect, Page } from '@playwright/test';

// Helper: Login and complete onboarding if needed
async function loginAndSetup(page: Page) {
  await page.goto('/login');
  await page.waitForLoadState('networkidle');

  await page.fill('input[id="email"]', 'e2etest@example.com');
  await page.fill('input[id="password"]', 'TestPass123!');
  await page.click('button[type="submit"]');

  await page.waitForURL(/\/(dashboard|onboarding|introduction)/);

  if (page.url().includes('onboarding') || page.url().includes('introduction')) {
    await completeOnboarding(page);
  }

  return page;
}

async function completeOnboarding(page: Page) {
  let iterations = 0;
  while ((page.url().includes('onboarding') || page.url().includes('introduction')) && iterations < 10) {
    iterations++;
    await page.waitForTimeout(1000); // Wait for page to stabilize

    const nextBtn = page.locator('button:has-text("Continue"), button:has-text("Next"), button:has-text("Skip")').first();
    if (await nextBtn.isVisible({ timeout: 2000 })) {
      const isEnabled = await nextBtn.isEnabled();
      if (isEnabled) {
        await nextBtn.click();
        await page.waitForLoadState('networkidle');
      } else {
        // Button disabled - fill any visible required inputs
        const inputs = page.locator('input:visible, textarea:visible, select:visible').first();
        if (await inputs.count() > 0) {
          await inputs.first().fill('Test');
        }
        await page.waitForTimeout(1000);
      }
    } else {
      // Check if we're on a form page that needs input
      const formInputs = page.locator('input[required]:visible, textarea[required]:visible, select[required]:visible');
      if (await formInputs.count() > 0) {
        await formInputs.first().fill('Test');
        await page.waitForTimeout(500);
      } else {
        break;
      }
    }
  }
}

async function completeMission(page: Page) {
  await page.goto('/missions');
  await page.waitForLoadState('networkidle');

  const missionCard = page.locator('[data-testid="mission-card"], .mission-card, .card').first();
  if (await missionCard.isVisible({ timeout: 5000 })) {
    await missionCard.click();
    await page.waitForLoadState('networkidle');

    const submitBtn = page.locator('button:has-text("Submit"), button[type="submit"]').first();
    if (await submitBtn.isVisible({ timeout: 3000 })) {
      const textInput = page.locator('textarea, input[type="text"]').first();
      if (await textInput.isVisible()) {
        await textInput.fill('Test answer');
      }
      await submitBtn.click();
      await page.waitForLoadState('networkidle');
    }
  }
}

test.describe('Progress/XP/Achievements', () => {
  test.beforeEach(async ({ page }) => {
    await loginAndSetup(page);
  });

  test('Progress page shows XP, level, streak elements', async ({ page }) => {
    await page.goto('/progress');
    await page.waitForLoadState('networkidle');

    // Check for XP display - look for "XP earned" label
    await expect(page.locator('text=/XP earned|XP/i').first()).toBeVisible({ timeout: 10000 });

    // Check for Level
    await expect(page.locator('text=/Level/i').first()).toBeVisible();

    // Check for Streak
    await expect(page.locator('text=/streak/i').first()).toBeVisible();

    // Check for Growth Score
    await expect(page.locator('text=/Growth Score|growth score/i').first()).toBeVisible();
  });

  test('Achievements page shows achievements or empty state', async ({ page }) => {
    await page.goto('/achievements');
    await page.waitForLoadState('networkidle');

    // Either show achievements or empty state message
    const hasAchievements = await page.locator('[data-testid="achievement"], .achievement-card, .achievement-item').count() > 0;
    if (hasAchievements) {
      await expect(page.locator('.achievement-card, [data-testid="achievement"]').first()).toBeVisible({ timeout: 10000 });
    } else {
      await expect(page.locator('text=/No achievements|Complete missions/i').first()).toBeVisible({ timeout: 10000 });
    }
  });

  test('Weekly review section exists on progress page', async ({ page }) => {
    await page.goto('/progress');
    await page.waitForLoadState('networkidle');

    // Weekly reviews section should exist (even if empty)
    const weeklyReviewExists = await page.locator('text=/Weekly Review|weekly review/i').count() > 0;
    if (weeklyReviewExists) {
      await expect(page.locator('text=/Weekly Review|weekly review/i').first()).toBeVisible({ timeout: 10000 });
    } else {
      // Empty state for weekly reviews is also acceptable
      await expect(page.locator('text=/No weekly review/i').first()).toBeVisible({ timeout: 10000 });
    }
  });
});

test.describe('Progress page empty states', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/login');
    await page.waitForLoadState('networkidle');
    await page.fill('input[id="email"]', `newuser_${Date.now()}@test.com`);
    await page.fill('input[id="password"]', 'TestPass123!');
    await page.click('button[type="submit"]');
    await page.waitForURL(/\/(dashboard|onboarding|introduction)/);

    let iterations = 0;
    while ((page.url().includes('onboarding') || page.url().includes('introduction')) && iterations < 10) {
      iterations++;
      const nextBtn = page.locator('button:has-text("Continue"), button:has-text("Next"), button:has-text("Skip")').first();
      if (await nextBtn.isVisible({ timeout: 2000 })) {
        const isEnabled = await nextBtn.isEnabled();
        if (isEnabled) {
          await nextBtn.click();
          await page.waitForLoadState('networkidle');
        } else {
          await page.waitForTimeout(1000);
        }
      } else {
        break;
      }
    }
  });

  test('Progress page shows empty state when no data', async ({ page }) => {
    await page.goto('/progress');
    await page.waitForLoadState('networkidle');

    // Should show empty state messaging
    await expect(page.locator('text=/journey starts|welcome|getting started|first mission/i')).toBeVisible({ timeout: 10000 });
  });

  test('Achievements page shows empty state when no achievements', async ({ page }) => {
    await page.goto('/achievements');
    await page.waitForLoadState('networkidle');

    await expect(page.locator('text=/No achievements|no achievements yet|Complete missions/i')).toBeVisible({ timeout: 10000 });

    await expect(page.locator('a[href="/missions"], button:has-text("Missions")')).toBeVisible();
  });
});
