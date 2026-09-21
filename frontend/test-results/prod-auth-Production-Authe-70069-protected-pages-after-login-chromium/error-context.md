# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: prod-auth.test.ts >> Production Authenticated Pages >> Can access protected pages after login
- Location: tests\prod-auth.test.ts:32:7

# Error details

```
TimeoutError: page.waitForURL: Timeout 30000ms exceeded.
=========================== logs ===========================
waiting for navigation until "load"
============================================================
```

# Page snapshot

```yaml
- generic [active] [ref=e1]:
  - main [ref=e2]:
    - generic [ref=e3]:
      - generic [ref=e4]: GURIQ
      - generic [ref=e10]:
        - generic [ref=e11]:
          - heading "Welcome back" [level=3] [ref=e12]
          - paragraph [ref=e13]: Sign in to continue your journey with Nova.
        - generic [ref=e15]:
          - generic [ref=e16]:
            - generic [ref=e17]: Email
            - textbox "Email" [ref=e18]:
              - /placeholder: you@example.com
              - text: testuser+prod123@gmail.com
          - generic [ref=e19]:
            - generic [ref=e20]: Password
            - textbox "Password" [ref=e21]:
              - /placeholder: ••••••••
              - text: TestPass123!
          - paragraph [ref=e22]: Invalid email or password.
          - button "Sign in" [ref=e23]
      - paragraph [ref=e24]:
        - text: Don't have an account?
        - link "Sign up" [ref=e25] [cursor=pointer]:
          - /url: /signup
  - alert [ref=e26]
```

# Test source

```ts
  1  | import { test, expect, Page } from '@playwright/test';
  2  | 
  3  | const BASE_URL = 'https://guriq-frontend.vercel.app';
  4  | const testEmail = 'testuser+prod123@gmail.com';
  5  | const testPassword = 'TestPass123!';
  6  | 
  7  | async function login(page: Page) {
  8  |   await page.goto(`${BASE_URL}/login`);
  9  |   await page.waitForSelector('input[name="email"], input[id="email"]', { timeout: 15000 });
  10 |   await page.fill('input[name="email"], input[id="email"]', testEmail);
  11 |   await page.fill('input[name="password"], input[id="password"]', testPassword);
  12 |   await page.click('button[type="submit"]:has-text("Sign in")');
  13 |   // Wait for navigation away from login
> 14 |   await page.waitForURL(url => !url.pathname.includes('/login'), { timeout: 30000 });
     |              ^ TimeoutError: page.waitForURL: Timeout 30000ms exceeded.
  15 | }
  16 | 
  17 | test.describe('Production Authenticated Pages', () => {
  18 |   test('Login works and stores token', async ({ page }) => {
  19 |     await login(page);
  20 |     
  21 |     // Should no longer be on login page
  22 |     await expect(page).not.toHaveURL(/.*\/login/, { timeout: 15000 });
  23 |     
  24 |     // Check token is stored in sessionStorage
  25 |     const hasToken = await page.evaluate(() => {
  26 |       return !!sessionStorage.getItem('guriq_access_token');
  27 |     });
  28 |     console.log('Token in sessionStorage:', hasToken);
  29 |     expect(hasToken).toBe(true);
  30 |   });
  31 | 
  32 |   test('Can access protected pages after login', async ({ page }) => {
  33 |     await login(page);
  34 |     
  35 |     // Token should exist
  36 |     let hasToken = await page.evaluate(() => sessionStorage.getItem('guriq_access_token'));
  37 |     expect(hasToken).toBeTruthy();
  38 |     
  39 |     // Navigate to dashboard directly
  40 |     await page.goto(`${BASE_URL}/dashboard`);
  41 |     await page.waitForLoadState('networkidle');
  42 |     
  43 |     // Should not be redirected to login
  44 |     await expect(page).not.toHaveURL(/.*\/login/, { timeout: 15000 });
  45 |     
  46 |     // Token should still exist
  47 |     hasToken = await page.evaluate(() => sessionStorage.getItem('guriq_access_token'));
  48 |     expect(hasToken).toBeTruthy();
  49 |   });
  50 | 
  51 |   test('Session persists across navigation', async ({ page }) => {
  52 |     await login(page);
  53 |     
  54 |     // Check token exists
  55 |     let hasToken = await page.evaluate(() => sessionStorage.getItem('guriq_access_token'));
  56 |     expect(hasToken).toBeTruthy();
  57 |     
  58 |     // Navigate to missions page
  59 |     await page.goto(`${BASE_URL}/missions`);
  60 |     await page.waitForLoadState('networkidle');
  61 |     
  62 |     // Token should still exist
  63 |     hasToken = await page.evaluate(() => sessionStorage.getItem('guriq_access_token'));
  64 |     expect(hasToken).toBeTruthy();
  65 |     
  66 |     // Should not be redirected to login
  67 |     await expect(page).not.toHaveURL(/.*\/login/, { timeout: 15000 });
  68 |   });
  69 | 
  70 |   test('Logout clears session', async ({ page }) => {
  71 |     await login(page);
  72 |     
  73 |     // Check token exists
  74 |     let hasToken = await page.evaluate(() => sessionStorage.getItem('guriq_access_token'));
  75 |     expect(hasToken).toBeTruthy();
  76 |     
  77 |     // Navigate to dashboard
  78 |     await page.goto(`${BASE_URL}/dashboard`);
  79 |     await page.waitForLoadState('networkidle');
  80 |     
  81 |     // Click logout button
  82 |     const logoutBtn = page.locator('button:has-text("Log out"), button:has-text("Logout"), button:has-text("Sign out")');
  83 |     if (await logoutBtn.count() > 0) {
  84 |       await logoutBtn.first().click();
  85 |       // After logout, should redirect to login
  86 |       await page.waitForURL(url => url.pathname.includes('/login'), { timeout: 15000 });
  87 |     }
  88 |     
  89 |     await expect(page).toHaveURL(/.*\/login/, { timeout: 15000 });
  90 |     
  91 |     // Token should be cleared
  92 |     hasToken = await page.evaluate(() => {
  93 |       return !!sessionStorage.getItem('guriq_access_token');
  94 |     });
  95 |     console.log('Token after logout:', hasToken);
  96 |     expect(hasToken).toBe(false);
  97 |   });
  98 | });
  99 | 
```