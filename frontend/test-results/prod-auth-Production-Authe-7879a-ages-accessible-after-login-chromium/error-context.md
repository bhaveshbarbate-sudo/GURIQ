# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: prod-auth.test.ts >> Production Authenticated Pages >> Protected pages accessible after login
- Location: tests\prod-auth.test.ts:40:7

# Error details

```
TimeoutError: page.waitForURL: Timeout 30000ms exceeded.
=========================== logs ===========================
waiting for navigation until "load"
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
  1   | import { test, expect, Page } from '@playwright/test';
  2   | 
  3   | const BASE_URL = 'https://guriq-frontend.vercel.app';
  4   | const testEmail = 'testuser+prod123@gmail.com';
  5   | const testPassword = 'TestPass123!';
  6   | 
  7   | async function login(page: Page) {
  8   |   await page.goto(`${BASE_URL}/login`);
  9   |   await page.waitForSelector('input[name="email"], input[id="email"]', { timeout: 15000 });
  10  |   await page.fill('input[name="email"], input[id="email"]', testEmail);
  11  |   await page.fill('input[name="password"], input[id="password"]', testPassword);
  12  |   await page.click('button[type="submit"]:has-text("Sign in")');
  13  |   // Wait for URL to change from login
  14  |   await page.waitForURL(url => !url.pathname.includes('/login'), { timeout: 30000 });
  15  | }
  16  | 
  17  | async function waitForDashboard(page: Page) {
  18  |   // Wait until we're on a protected page (not login/signup/introduction/onboarding)
> 19  |   await page.waitForURL(url => {
      |              ^ TimeoutError: page.waitForURL: Timeout 30000ms exceeded.
  20  |     const path = url.pathname;
  21  |     return !path.includes('/login') && !path.includes('/signup') && 
  22  |            !path.includes('/introduction') && !path.includes('/onboarding');
  23  |   }, { timeout: 30000 });
  24  | }
  25  | 
  26  | test.describe('Production Authenticated Pages', () => {
  27  |   test('Login works', async ({ page }) => {
  28  |     await login(page);
  29  |     // Should no longer be on login page
  30  |     await expect(page).not.toHaveURL(/.*\/login/, { timeout: 15000 });
  31  |     
  32  |     // Check token is stored
  33  |     const hasToken = await page.evaluate(() => {
  34  |       return !!sessionStorage.getItem('guriq_access_token');
  35  |     });
  36  |     console.log('Token in sessionStorage after login:', hasToken);
  37  |     expect(hasToken).toBe(true);
  38  |   });
  39  | 
  40  |   test('Protected pages accessible after login', async ({ page }) => {
  41  |     await login(page);
  42  |     await waitForDashboard(page);
  43  |     
  44  |     // Should be on a protected page now
  45  |     const currentUrl = page.url();
  46  |     console.log('Current URL after login:', currentUrl);
  47  |     
  48  |     // Token should persist
  49  |     const hasToken = await page.evaluate(() => {
  50  |       return !!sessionStorage.getItem('guriq_access_token');
  51  |     });
  52  |     expect(hasToken).toBe(true);
  53  |     
  54  |     // Should not be redirected to login
  55  |     await expect(page).not.toHaveURL(/.*\/login/, { timeout: 15000 });
  56  |   });
  57  | 
  58  |   test('Session persists across navigation', async ({ page }) => {
  59  |     await login(page);
  60  |     await waitForDashboard(page);
  61  |     
  62  |     // Check token exists
  63  |     let hasToken = await page.evaluate(() => sessionStorage.getItem('guriq_access_token'));
  64  |     expect(hasToken).toBeTruthy();
  65  |     
  66  |     // Navigate to another page
  67  |     await page.goto(`${BASE_URL}/missions`);
  68  |     await page.waitForLoadState('networkidle');
  69  |     
  70  |     // Token should still exist
  71  |     hasToken = await page.evaluate(() => sessionStorage.getItem('guriq_access_token'));
  72  |     expect(hasToken).toBeTruthy();
  73  |     
  74  |     // Should not be redirected to login
  75  |     await expect(page).not.toHaveURL(/.*\/login/, { timeout: 15000 });
  76  |   });
  77  | 
  78  |   test('Logout works', async ({ page }) => {
  79  |     await login(page);
  80  |     await waitForDashboard(page);
  81  |     
  82  |     // Click logout button
  83  |     const logoutBtn = page.locator('button:has-text("Log out"), button:has-text("Logout"), button:has-text("Sign out")');
  84  |     if (await logoutBtn.count() > 0) {
  85  |       await logoutBtn.first().click();
  86  |       // After logout, should redirect to login
  87  |       await page.waitForURL(url => url.pathname.includes('/login'), { timeout: 15000 });
  88  |     }
  89  |     
  90  |     await expect(page).toHaveURL(/.*\/login/, { timeout: 15000 });
  91  |     
  92  |     // Token should be cleared
  93  |     const hasToken = await page.evaluate(() => {
  94  |       return !!sessionStorage.getItem('guriq_access_token');
  95  |     });
  96  |     console.log('Token after logout:', hasToken);
  97  |     expect(hasToken).toBe(false);
  98  |   });
  99  | });
  100 | 
```