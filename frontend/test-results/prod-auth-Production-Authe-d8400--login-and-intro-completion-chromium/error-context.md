# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: prod-auth.test.ts >> Production Authenticated Pages >> Dashboard accessible after login and intro completion
- Location: tests\prod-auth.test.ts:51:7

# Error details

```
Error: expect(page).not.toHaveURL(expected) failed

Expected pattern: not /.*\/login/
Received string: "https://guriq-frontend.vercel.app/login"
Timeout: 15000ms

Call log:
  - Expect "not toHaveURL" with timeout 15000ms
    33 × locator resolved to <html lang="en" class="interfont_99a6a3ad-module__wm6rRa__variable space_groteskfont_573f9eb2-module__NglxMW__variable">…</html>
       - unexpected value "https://guriq-frontend.vercel.app/login"

```

```yaml
- alert
- main:
  - text: GURIQ
  - heading "Welcome back" [level=3]
  - paragraph: Sign in to continue your journey with Nova.
  - text: Email
  - textbox "Email":
    - /placeholder: you@example.com
  - text: Password
  - textbox "Password":
    - /placeholder: ••••••••
  - button "Sign in"
  - paragraph:
    - text: Don't have an account?
    - link "Sign up":
      - /url: /signup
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
  8  | async function waitForNetworkIdle(page: Page, timeout = 10000) {
  9  |   await page.waitForLoadState('networkidle', { timeout });
  10 | }
  11 | 
  12 | async function login(page: Page) {
  13 |   await page.goto(`${BASE_URL}/login`);
  14 |   await waitForNetworkIdle(page);
  15 |   await page.fill('input[name="email"], input[id="email"]', testEmail);
  16 |   await page.fill('input[name="password"], input[id="password"]', testPassword);
  17 |   await page.click('button[type="submit"]:has-text("Sign in")');
  18 |   await waitForNetworkIdle(page);
  19 | }
  20 | 
  21 | async function completeIntroduction(page: Page) {
  22 |   if (page.url().includes('/introduction')) {
  23 |     await page.fill('input[placeholder*="Alex"], input[placeholder*="call you"]', 'Test User');
  24 |     await page.click('button:has-text("Next")');
  25 |     
  26 |     await page.waitForURL(/.*\/introduction/);
  27 |     await page.click('button:has-text("Career/Skills")');
  28 |     await page.click('button:has-text("Next")');
  29 |     
  30 |     await page.waitForURL(/.*\/introduction/);
  31 |     await page.fill('textarea', 'Learn to code');
  32 |     await page.click('button:has-text("Next")');
  33 |     
  34 |     await page.waitForURL(/.*\/introduction/);
  35 |     await page.click('button:has-text("I don\'t know where to start")');
  36 |     await page.click('button:has-text("Next")');
  37 |     
  38 |     await page.waitForURL(/.*\/introduction/);
  39 |     await page.click('button:has-text("30-60 minutes")');
  40 |     await page.click('button:has-text("Start My Journey")');
  41 |     await page.waitForLoadState('networkidle');
  42 |   }
  43 | }
  44 | 
  45 | test.describe('Production Authenticated Pages', () => {
  46 |   test('Login works and redirects to introduction', async ({ page }) => {
  47 |     await login(page);
  48 |     await expect(page).toHaveURL(/.*\/introduction/, { timeout: 15000 });
  49 |   });
  50 | 
  51 |   test('Dashboard accessible after login and intro completion', async ({ page }) => {
  52 |     await login(page);
  53 |     await completeIntroduction(page);
  54 |     
  55 |     const hasToken = await page.evaluate(() => {
  56 |       return !!sessionStorage.getItem('guriq_access_token');
  57 |     });
  58 |     console.log('Token in sessionStorage:', hasToken);
  59 |     
  60 |     await page.goto(`${BASE_URL}/dashboard`);
  61 |     await waitForNetworkIdle(page);
  62 |     
> 63 |     await expect(page).not.toHaveURL(/.*\/login/, { timeout: 15000 });
     |                            ^ Error: expect(page).not.toHaveURL(expected) failed
  64 |   });
  65 | 
  66 |   test('Logout works', async ({ page }) => {
  67 |     await login(page);
  68 |     await completeIntroduction(page);
  69 |     
  70 |     await page.goto(`${BASE_URL}/dashboard`);
  71 |     await waitForNetworkIdle(page);
  72 |     
  73 |     const logoutBtn = page.locator('button:has-text("Logout"), button:has-text("Sign out")');
  74 |     if (await logoutBtn.count() > 0) {
  75 |       await logoutBtn.first().click();
  76 |       await waitForNetworkIdle(page);
  77 |       await expect(page).toHaveURL(/.*\/login/, { timeout: 15000 });
  78 |     } else {
  79 |       await page.goto(`${BASE_URL}/login`);
  80 |       await expect(page).toHaveURL(/.*\/login/);
  81 |     }
  82 |   });
  83 | });
  84 | 
```