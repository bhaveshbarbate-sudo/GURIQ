import { test, expect, Page } from '@playwright/test';

const BASE_URL = process.env.PLAYWRIGHT_BASE_URL || 'http://localhost:3005';

test.describe('Intro Debug', () => {
  let page: Page;

  test.beforeEach(async ({ browser }) => {
    const context = await browser.newContext();
    page = await context.newPage();
  });

  test.afterEach(async () => {
    await page.close();
  });

  test('debug intro steps', async () => {
    const uniqueEmail = `qa-intro-${Date.now()}@example.com`;
    await page.goto(`${BASE_URL}/signup`);
    await page.waitForLoadState('networkidle');
    await page.fill('input[name="fullName"], input[id="fullName"]', 'Intro Debug');
    await page.fill('input[name="email"], input[id="email"]', uniqueEmail);
    await page.fill('input[name="password"], input[id="password"]', 'TestPass123!');
    await page.click('button[type="submit"]:has-text("Create account")');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1000);
    console.log('URL after signup:', page.url());

    // Step 0: name
    await page.fill('input[type="text"]', 'Intro Debug');
    await page.screenshot({ path: 'test-results/intro-step0.png' });
    const nextBtn = page.locator('button:has-text("Next")').first();
    await nextBtn.waitFor({ state: 'visible' });
    await expect(nextBtn).toBeEnabled();
    console.log('Next button enabled:', await nextBtn.isEnabled());
    await nextBtn.click();
    await page.waitForTimeout(500);
    console.log('URL step1:', page.url());
    await page.screenshot({ path: 'test-results/intro-step1.png' });

    // Step 1: focus_area
    const buttons1 = await page.locator('button').allTextContents();
    console.log('Step1 buttons:', buttons1.slice(0, 12));
    await page.click('button:has-text("Studies")');
    await page.click('button:has-text("Next")');
    await page.waitForTimeout(500);
    console.log('URL step2:', page.url());
    await page.screenshot({ path: 'test-results/intro-step2.png' });

    // Step 2: goal
    await page.fill('textarea', 'Learn Python');
    await page.click('button:has-text("Next")');
    await page.waitForTimeout(500);
    console.log('URL step3:', page.url());
    await page.screenshot({ path: 'test-results/intro-step3.png' });

    // Step 3: challenge
    const buttons3 = await page.locator('button').allTextContents();
    console.log('Step3 buttons:', buttons3.slice(0, 12));
    await page.click('button:has-text("I don\'t know where to start")');
    await page.click('button:has-text("Next")');
    await page.waitForTimeout(500);
    console.log('URL step4:', page.url());
    await page.screenshot({ path: 'test-results/intro-step4.png' });

    // Step 4: daily_time
    const buttons4 = await page.locator('button').allTextContents();
    console.log('Step4 buttons:', buttons4.slice(0, 12));
    await page.click('button:has-text("30-60 minutes")');
    await page.waitForTimeout(500);
    await page.screenshot({ path: 'test-results/intro-step4b.png' });
    const buttons5 = await page.locator('button').allTextContents();
    console.log('Step4 final buttons:', buttons5.slice(0, 12));
    await page.click('button:has-text("Start My Journey")');
    await page.waitForTimeout(3000);
    console.log('URL after complete:', page.url());
    await page.screenshot({ path: 'test-results/intro-complete.png' });
  });
});