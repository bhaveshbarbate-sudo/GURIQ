# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: prod-auth.test.ts >> Production Authenticated Pages >> Logout works
- Location: tests\prod-auth.test.ts:67:7

# Error details

```
TimeoutError: page.waitForURL: Timeout 30000ms exceeded.
=========================== logs ===========================
waiting for navigation until "load"
  navigated to "https://guriq-frontend.vercel.app/onboarding"
  navigated to "https://guriq-frontend.vercel.app/onboarding"
============================================================
```

# Page snapshot

```yaml
- generic [active] [ref=e1]:
  - alert [ref=e2]
  - generic [ref=e3]:
    - complementary [ref=e4]:
      - link "GURIQ home" [ref=e6] [cursor=pointer]:
        - /url: /
        - generic [ref=e7]: GURIQ
      - navigation [ref=e13]:
        - generic [ref=e14]: Grow
        - generic [ref=e17]: Understand
        - generic [ref=e20]: You
      - navigation [ref=e23]:
        - link "Dashboard" [ref=e24] [cursor=pointer]:
          - /url: /dashboard
        - link "Roadmap" [ref=e30] [cursor=pointer]:
          - /url: /roadmap
        - link "Today's Missions" [ref=e34] [cursor=pointer]:
          - /url: /missions
        - link "Progress" [ref=e38] [cursor=pointer]:
          - /url: /progress
        - link "Nova" [ref=e41] [cursor=pointer]:
          - /url: /nova
        - link "Achievements" [ref=e44] [cursor=pointer]:
          - /url: /achievements
        - link "Profile" [ref=e48] [cursor=pointer]:
          - /url: /profile
      - generic [ref=e52]:
        - generic [ref=e53]:
          - generic [ref=e54]: T
          - generic [ref=e55]:
            - paragraph [ref=e56]: testuser+prod123
            - paragraph [ref=e57]: testuser+prod123@gmail.com
        - button "Log out" [ref=e58]
    - generic [ref=e62]:
      - banner [ref=e63]:
        - generic [ref=e64]:
          - generic [ref=e65]:
            - link "GURIQ home" [ref=e66] [cursor=pointer]:
              - /url: /dashboard
              - generic [ref=e67]: GURIQ
            - generic [ref=e73]: Onboarding
          - link "Search" [ref=e74] [cursor=pointer]:
            - /url: /search
          - link "Notifications" [ref=e78] [cursor=pointer]:
            - /url: /notifications
          - link "Open Nova" [ref=e83] [cursor=pointer]:
            - /url: /nova
          - link "Profile" [ref=e86] [cursor=pointer]:
            - /url: /profile
            - generic [ref=e87]: T
            - generic [ref=e88]: testuser+prod123
      - main [ref=e89]:
        - main [ref=e91]:
          - generic [ref=e92]:
            - generic [ref=e93]:
              - heading "Before we begin" [level=3] [ref=e94]
              - paragraph [ref=e95]: Nova will ask a few questions to understand your goals and build your personal roadmap.
            - button "Start conversation" [ref=e97]
  - button "Open Nova assistant" [ref=e99]
```

# Test source

```ts
  1  | import { test, expect, Page } from '@playwright/test';
  2  | 
  3  | const BASE_URL = 'https://guriq-frontend.vercel.app';
  4  | const API_URL = 'https://guriq-backend-fixed.onrender.com';
  5  | const testEmail = 'testuser+prod123@gmail.com';
  6  | const testPassword = 'TestPass123!';
  7  | 
  8  | async function login(page: Page) {
  9  |   await page.goto(`${BASE_URL}/login`);
  10 |   await page.waitForSelector('input[name="email"], input[id="email"]', { timeout: 15000 });
  11 |   await page.fill('input[name="email"], input[id="email"]', testEmail);
  12 |   await page.fill('input[name="password"], input[id="password"]', testPassword);
  13 |   await page.click('button[type="submit"]:has-text("Sign in")');
  14 |   // Wait for navigation instead of network idle
> 15 |   await page.waitForURL(/.*\/introduction|.*\/dashboard/, { timeout: 30000 });
     |              ^ TimeoutError: page.waitForURL: Timeout 30000ms exceeded.
  16 | }
  17 | 
  18 | async function completeIntroduction(page: Page) {
  19 |   if (page.url().includes('/introduction')) {
  20 |     // Fill name
  21 |     await page.fill('input[placeholder*="Alex"], input[placeholder*="call you"]', 'Test User');
  22 |     await page.click('button:has-text("Next")');
  23 |     
  24 |     // Select focus area
  25 |     await page.waitForSelector('button:has-text("Career/Skills"), button:has-text("Studies")', { timeout: 10000 });
  26 |     await page.click('button:has-text("Career/Skills")');
  27 |     await page.click('button:has-text("Next")');
  28 |     
  29 |     // Fill goal
  30 |     await page.waitForSelector('textarea', { timeout: 10000 });
  31 |     await page.fill('textarea', 'Learn to code');
  32 |     await page.click('button:has-text("Next")');
  33 |     
  34 |     // Select challenge
  35 |     await page.waitForSelector('button:has-text("I don\'t know where to start")', { timeout: 10000 });
  36 |     await page.click('button:has-text("I don\'t know where to start")');
  37 |     await page.click('button:has-text("Next")');
  38 |     
  39 |     // Select time
  40 |     await page.waitForSelector('button:has-text("30-60 minutes")', { timeout: 10000 });
  41 |     await page.click('button:has-text("30-60 minutes")');
  42 |     await page.click('button:has-text("Start My Journey")');
  43 |     await page.waitForURL(/.*\/dashboard/, { timeout: 30000 });
  44 |   }
  45 | }
  46 | 
  47 | test.describe('Production Authenticated Pages', () => {
  48 |   test('Login works and redirects to introduction', async ({ page }) => {
  49 |     await login(page);
  50 |     await expect(page).toHaveURL(/.*\/introduction/, { timeout: 15000 });
  51 |   });
  52 | 
  53 |   test('Dashboard accessible after login and intro completion', async ({ page }) => {
  54 |     await login(page);
  55 |     await completeIntroduction(page);
  56 |     
  57 |     // Verify token is stored
  58 |     const hasToken = await page.evaluate(() => {
  59 |       return !!sessionStorage.getItem('guriq_access_token');
  60 |     });
  61 |     console.log('Token in sessionStorage:', hasToken);
  62 |     
  63 |     // Should be on dashboard now
  64 |     await expect(page).toHaveURL(/.*\/dashboard/, { timeout: 15000 });
  65 |   });
  66 | 
  67 |   test('Logout works', async ({ page }) => {
  68 |     await login(page);
  69 |     await completeIntroduction(page);
  70 |     
  71 |     // Find and click logout button
  72 |     const logoutBtn = page.locator('button:has-text("Logout"), button:has-text("Sign out")');
  73 |     if (await logoutBtn.count() > 0) {
  74 |       await logoutBtn.first().click();
  75 |       await page.waitForURL(/.*\/login/, { timeout: 15000 });
  76 |     }
  77 |     
  78 |     await expect(page).toHaveURL(/.*\/login/, { timeout: 15000 });
  79 |   });
  80 | });
  81 | 
```