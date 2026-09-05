import { test, expect, Page, Browser, chromium } from '@playwright/test';

const BASE_URL = 'http://localhost:3000';

async function waitForNetworkIdle(page: Page, timeout = 5000) {
  await page.waitForLoadState('networkidle', { timeout });
}

async function takeScreenshot(page: Page, name: string) {
  await page.screenshot({ path: `screenshots/${name}.png`, fullPage: true });
}

async function checkConsoleErrors(page: Page): Promise<string[]> {
  const errors: string[] = [];
  page.on('console', msg => {
    if (msg.type() === 'error') {
      errors.push(msg.text());
    }
  });
  page.on('pageerror', err => {
    errors.push(err.message);
  });
  return errors;
}

async function testLandingPage(page: Page) {
  console.log('\n=== Testing Landing Page ===');
  await page.goto(BASE_URL);
  await waitForNetworkIdle(page);

  // Check for hero section
  await expect(page.locator('h1')).toContainText(/GURIQ|growth/i);

  // Check for CTA button
  const ctaButton = page.locator('button:has-text("Start Your Journey"), a:has-text("Start Your Journey")');
  await expect(ctaButton.first()).toBeVisible();

  await takeScreenshot(page, '01-landing');
  console.log('✓ Landing page loaded');
}

async function testSignup(page: Page) {
  console.log('\n=== Testing Signup ===');
  await page.goto(`${BASE_URL}/signup`);
  await waitForNetworkIdle(page);

  // Fill signup form
  await page.fill('input[name="email"], input[type="email"]', `test${Date.now()}@example.com`);
  await page.fill('input[name="password"], input[type="password"]', 'TestPass123!');
  await page.fill('input[name="confirmPassword"], input[placeholder*="confirm" i]', 'TestPass123!');

  await page.click('button[type="submit"]:has-text("Sign up"), button:has-text("Sign up")');
  await waitForNetworkIdle(page);

  // Should redirect to onboarding or dashboard
  await expect(page).toHaveURL(/\/onboarding|\/dashboard/);

  await takeScreenshot(page, '02-signup');
  console.log('✓ Signup completed');
}

async function testLogin(page: Page) {
  console.log('\n=== Testing Login ===');
  await page.goto(`${BASE_URL}/login`);
  await waitForNetworkIdle(page);

  // We need a valid user - let's just check the page loads
  await expect(page.locator('input[type="email"], input[name="email"]')).toBeVisible();
  await expect(page.locator('input[type="password"], input[name="password"]')).toBeVisible();
  await expect(page.locator('button[type="submit"]:has-text("Log in"), button:has-text("Log in")')).toBeVisible();

  await takeScreenshot(page, '03-login-page');
  console.log('✓ Login page loaded');
}

async function testOnboarding(page: Page) {
  console.log('\n=== Testing Onboarding ===');
  await page.goto(`${BASE_URL}/onboarding`);
  await waitForNetworkIdle(page);

  // Check onboarding page loads (may redirect if not authenticated)
  const url = page.url();
  if (url.includes('/login')) {
    console.log('  → Redirected to login (expected if not authenticated)');
    await takeScreenshot(page, '04-onboarding-redirect');
    return;
  }

  // Check for onboarding content
  await expect(page.locator('h1, h2')).toContainText(/onboarding|welcome|get started/i);

  await takeScreenshot(page, '04-onboarding');
  console.log('✓ Onboarding page loaded');
}

async function testDashboard(page: Page) {
  console.log('\n=== Testing Dashboard ===');
  await page.goto(`${BASE_URL}/dashboard`);
  await waitForNetworkIdle(page);

  const url = page.url();
  if (url.includes('/login') || url.includes('/onboarding')) {
    console.log(`  → Redirected to ${url} (expected if not authenticated or onboarding incomplete)`);
    await takeScreenshot(page, '05-dashboard-redirect');
    return;
  }

  // Check for dashboard content
  await expect(page.locator('h1')).toContainText(/dashboard|welcome/i);

  await takeScreenshot(page, '05-dashboard');
  console.log('✓ Dashboard loaded');
}

async function testRoadmap(page: Page) {
  console.log('\n=== Testing Roadmap ===');
  await page.goto(`${BASE_URL}/roadmap`);
  await waitForNetworkIdle(page);

  const url = page.url();
  if (url.includes('/login') || url.includes('/onboarding')) {
    console.log(`  → Redirected to ${url} (expected if not authenticated)`);
    await takeScreenshot(page, '06-roadmap-redirect');
    return;
  }

  // Check for roadmap content
  await expect(page.locator('h1')).toContainText(/roadmap/i);

  await takeScreenshot(page, '06-roadmap');
  console.log('✓ Roadmap loaded');
}

async function testMissions(page: Page) {
  console.log('\n=== Testing Missions ===');
  await page.goto(`${BASE_URL}/missions`);
  await waitForNetworkIdle(page);

  const url = page.url();
  if (url.includes('/login') || url.includes('/onboarding')) {
    console.log(`  → Redirected to ${url} (expected if not authenticated)`);
    await takeScreenshot(page, '07-missions-redirect');
    return;
  }

  // Check for missions content
  await expect(page.locator('h1')).toContainText(/mission/i);

  await takeScreenshot(page, '07-missions');
  console.log('✓ Missions loaded');
}

async function testProgress(page: Page) {
  console.log('\n=== Testing Progress ===');
  await page.goto(`${BASE_URL}/progress`);
  await waitForNetworkIdle(page);

  const url = page.url();
  if (url.includes('/login') || url.includes('/onboarding')) {
    console.log(`  → Redirected to ${url} (expected if not authenticated)`);
    await takeScreenshot(page, '08-progress-redirect');
    return;
  }

  await expect(page.locator('h1')).toContainText(/progress/i);

  await takeScreenshot(page, '08-progress');
  console.log('✓ Progress loaded');
}

async function testNova(page: Page) {
  console.log('\n=== Testing Nova ===');
  await page.goto(`${BASE_URL}/nova`);
  await waitForNetworkIdle(page);

  const url = page.url();
  if (url.includes('/login') || url.includes('/onboarding')) {
    console.log(`  → Redirected to ${url} (expected if not authenticated)`);
    await takeScreenshot(page, '09-nova-redirect');
    return;
  }

  await expect(page.locator('h1')).toContainText(/nova|chat/i);

  await takeScreenshot(page, '09-nova');
  console.log('✓ Nova loaded');
}

async function testProfile(page: Page) {
  console.log('\n=== Testing Profile ===');
  await page.goto(`${BASE_URL}/profile`);
  await waitForNetworkIdle(page);

  const url = page.url();
  if (url.includes('/login') || url.includes('/onboarding')) {
    console.log(`  → Redirected to ${url} (expected if not authenticated)`);
    await takeScreenshot(page, '10-profile-redirect');
    return;
  }

  await expect(page.locator('h1')).toContainText(/profile|settings/i);

  await takeScreenshot(page, '10-profile');
  console.log('✓ Profile loaded');
}

async function testResponsive(page: Page) {
  console.log('\n=== Testing Responsive Behavior ===');

  // Test mobile viewport
  await page.setViewportSize({ width: 375, height: 667 });
  await page.goto(BASE_URL);
  await waitForNetworkIdle(page);
  await takeScreenshot(page, '11-mobile-landing');

  // Check mobile navigation exists
  const mobileNav = page.locator('[data-testid="mobile-nav"], nav[role="navigation"]').first();
  if (await mobileNav.isVisible().catch(() => false)) {
    console.log('  ✓ Mobile navigation visible');
  }

  // Test tablet viewport
  await page.setViewportSize({ width: 768, height: 1024 });
  await page.goto(`${BASE_URL}/dashboard`);
  await waitForNetworkIdle(page);
  await takeScreenshot(page, '12-tablet-dashboard');

  // Test desktop viewport
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`${BASE_URL}/dashboard`);
  await waitForNetworkIdle(page);
  await takeScreenshot(page, '13-desktop-dashboard');

  console.log('✓ Responsive tests completed');
}

async function testProtectedRoutesRedirect(page: Page) {
  console.log('\n=== Testing Protected Route Redirects ===');

  const protectedRoutes = ['/dashboard', '/roadmap', '/missions', '/progress', '/nova', '/profile', '/achievements'];

  for (const route of protectedRoutes) {
    await page.goto(`${BASE_URL}${route}`);
    await waitForNetworkIdle(page);

    if (page.url().includes('/login')) {
      console.log(`  ✓ ${route} → redirects to login`);
    } else if (page.url().includes('/onboarding')) {
      console.log(`  ✓ ${route} → redirects to onboarding`);
    } else {
      console.log(`  ? ${route} → accessible (may be authenticated)`);
    }
  }
}

async function runFullJourney() {
  console.log('Starting full user journey test...');
  console.log('Base URL:', BASE_URL);

  const browser = await chromium.launch({ headless: false, slowMo: 100 });
  const context = await browser.newContext();
  const page = await context.newPage();

  // Create screenshots directory
  const fs = require('fs');
  if (!fs.existsSync('screenshots')) {
    fs.mkdirSync('screenshots');
  }

  const consoleErrors: string[] = [];
  page.on('console', msg => {
    if (msg.type() === 'error') {
      consoleErrors.push(`[Console Error] ${msg.text()}`);
    }
  });
  page.on('pageerror', err => {
    consoleErrors.push(`[Page Error] ${err.message}`);
  });

  try {
    await testLandingPage(page);
    await testSignup(page);
    await testLogin(page);
    await testOnboarding(page);
    await testDashboard(page);
    await testRoadmap(page);
    await testMissions(page);
    await testProgress(page);
    await testNova(page);
    await testProfile(page);
    await testProtectedRoutesRedirect(page);
    await testResponsive(page);

    console.log('\n=== Console Errors ===');
    if (consoleErrors.length === 0) {
      console.log('No console errors detected ✓');
    } else {
      consoleErrors.forEach(err => console.log('  ✗', err));
    }

    console.log('\n=== Journey Test Complete ===');
  } catch (error) {
    console.error('\n✗ Test failed:', error);
    await takeScreenshot(page, 'error-state');
  } finally {
    await browser.close();
  }
}

runFullJourney().catch(console.error);