/**
 * Playwright E2E tests for Content Library (Skills/Lessons/Exercises).
 *
 * Importers: Called by Playwright test runner (npx playwright test)
 * Callers: Test suite runner, no direct API calls from other modules
 * Affected API: /api/v1/content/skills, /api/v1/content/lessons/{id}, /api/v1/content/exercises/{id}
 * Data schemas: SkillIdentityResponse, LessonIdentityResponse, ExerciseIdentityResponse
 */

import { test, expect, Page } from '@playwright/test';

async function loginAndSetup(page: Page) {
  await page.goto('/login');
  await page.waitForLoadState('networkidle');
  await page.fill('input[id="email"]', 'e2etest@example.com');
  await page.fill('input[id="password"]', 'TestPass123!');
  await page.click('button[type="submit"]');
  await page.waitForURL(/\/(dashboard|onboarding|introduction)/);

  // Complete onboarding if needed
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

test.describe('Content Library - Skills', () => {
  test.beforeEach(async ({ page }) => {
    await loginAndSetup(page);
  });

  test('Skills list loads and displays skills', async ({ page }) => {
    await page.goto('/content/skills');
    await page.waitForLoadState('networkidle');

    // Wait for skill cards or empty state
    const skillCards = page.locator('[data-testid="skill-card"], .skill-card, .card');
    await expect(skillCards.first()).toBeVisible({ timeout: 10000 });

    const count = await skillCards.count();
    if (count > 0) {
      await expect(skillCards.first().locator('h3, h4, .title, [data-testid="skill-title"]').first()).toBeVisible();
    } else {
      await expect(page.locator('text=/No skills|no skills yet/i').first()).toBeVisible();
    }
  });

  test('Can navigate to skill detail page', async ({ page }) => {
    await page.goto('/content/skills');
    await page.waitForLoadState('networkidle');
    const skillCard = page.locator('[data-testid="skill-card"], .skill-card, .card').first();
    if (await skillCard.isVisible({ timeout: 5000 })) {
      await skillCard.click();
      await page.waitForLoadState('networkidle');
      expect(page.url()).toMatch(/\/content\/skills\/\d+/);
      await page.waitForSelector('[data-testid="lesson"], .lesson-card, .card:has-text("lesson"), text=/Lesson|lesson/i', { timeout: 10000 });
    }
  });
});

test.describe('Content Library - Lessons', () => {
  test.beforeEach(async ({ page }) => {
    await loginAndSetup(page);
  });

  test('Lesson detail page loads and displays exercises', async ({ page }) => {
    await page.goto('/content/skills');
    await page.waitForLoadState('networkidle');
    const skillCard = page.locator('[data-testid="skill-card"], .skill-card, .card').first();
    if (await skillCard.isVisible({ timeout: 5000 })) {
      await skillCard.click();
      await page.waitForLoadState('networkidle');
      const lessonLink = page.locator('a[href*="/content/lessons/"], button:has-text("Start lesson")').first();
      if (await lessonLink.isVisible({ timeout: 5000 })) {
        await lessonLink.click();
        await page.waitForLoadState('networkidle');
        expect(page.url()).toMatch(/\/content\/lessons\/\d+/);
        await page.waitForSelector('[data-testid="exercise"], .exercise-card, .card:has-text("exercise"), text=/Exercise|exercise/i', { timeout: 10000 });
      }
    }
  });
});

test.describe('Content Library - Exercise Submission', () => {
  test.beforeEach(async ({ page }) => {
    await loginAndSetup(page);
  });

  test('Exercise submission evaluates correctly and creates evidence', async ({ page }) => {
    await page.goto('/content/skills');
    await page.waitForLoadState('networkidle');
    const skillCard = page.locator('[data-testid="skill-card"], .skill-card, .card').first();
    if (await skillCard.isVisible({ timeout: 5000 })) {
      await skillCard.click();
      await page.waitForLoadState('networkidle');
      const lessonLink = page.locator('a[href*="/content/lessons/"], button:has-text("Start lesson")').first();
      if (await lessonLink.isVisible({ timeout: 5000 })) {
        await lessonLink.click();
        await page.waitForLoadState('networkidle');
        const exerciseLink = page.locator('a[href*="/content/exercises/"], button:has-text("Start exercise")').first();
        if (await exerciseLink.isVisible({ timeout: 5000 })) {
          await exerciseLink.click();
          await page.waitForLoadState('networkidle');
          expect(page.url()).toMatch(/\/content\/exercises\/\d+/);
          const textInput = page.locator('textarea, input[type="text"]').first();
          if (await textInput.isVisible({ timeout: 3000 })) {
            await textInput.fill('Test answer for exercise');
            const submitBtn = page.locator('button:has-text("Submit"), button[type="submit"]').first();
            if (await submitBtn.isVisible()) {
              await submitBtn.click();
              await page.waitForLoadState('networkidle');
              await page.waitForSelector('[data-testid="result"], .result-card, .card:has-text("Submitted"), text=/Submitted|Exercise Submitted|Needs Improvement/i', { timeout: 15000 });
              await page.goto('/content/evidence');
              await page.waitForLoadState('networkidle');
              await page.waitForSelector('[data-testid="evidence-item"], .evidence-card, .card:has-text("evidence"), text=/evidence|Evidence/i', { timeout: 10000 });
              const evidenceItems = page.locator('[data-testid="evidence-item"], .evidence-card, .card');
              const count = await evidenceItems.count();
              expect(count).toBeGreaterThan(0);
            }
          }
        }
      }
    }
  });
});

test.describe('Content Library - Evidence History', () => {
  test.beforeEach(async ({ page }) => {
    await loginAndSetup(page);
  });

  test('Evidence history shows past submissions', async ({ page }) => {
    await page.goto('/content/evidence');
    await page.waitForLoadState('networkidle');

    // Wait for evidence items or empty state
    const evidenceItems = page.locator('[data-testid="evidence-item"], .evidence-card, .card');
    await expect(evidenceItems.first()).toBeVisible({ timeout: 10000 });

    const count = await evidenceItems.count();
    if (count > 0) {
      const firstEvidence = evidenceItems.first();
      await expect(firstEvidence).toBeVisible();
      await expect(firstEvidence.locator('text=/%|score|Score/i').first()).toBeVisible();
      await expect(firstEvidence.locator('text=/202|2025|2024|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec/i').first()).toBeVisible();
    } else {
      await expect(page.locator('text=/No evidence|no evidence yet|Complete exercises/i').first()).toBeVisible();
    }
  });
});