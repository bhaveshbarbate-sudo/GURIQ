# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: e2e-user-journey.test.ts >> GURIQ User Journey E2E Tests >> should test protected routes redirect to login
- Location: tests\e2e-user-journey.test.ts:155:7

# Error details

```
Error: page.goto: net::ERR_CONNECTION_REFUSED at http://localhost:3000/dashboard
Call log:
  - navigating to "http://localhost:3000/dashboard", waiting until "load"

```

# Test source

```ts
  59  |     await expect(page.locator('input[type="email"], input[name="email"]')).toBeVisible();
  60  |     await expect(page.locator('input[type="password"], input[name="password"]')).toBeVisible();
  61  |     await expect(page.locator('button[type="submit"]:has-text("Sign in"), button:has-text("Sign in")')).toBeVisible();
  62  | 
  63  |     // Check for heading content (CardTitle renders as h3)
  64  |     await expect(page.locator('h3')).toContainText(/welcome back/i);
  65  | 
  66  |     await takeScreenshot(page, '03-login-page');
  67  |   });
  68  | 
  69  |   test('should redirect unauthenticated users to login', async () => {
  70  |     const protectedRoutes = ['/dashboard', '/roadmap', '/missions', '/progress', '/nova', '/profile', '/achievements'];
  71  | 
  72  |     for (const route of protectedRoutes) {
  73  |       await page.goto(`${BASE_URL}${route}`);
  74  |       await waitForNetworkIdle(page);
  75  | 
  76  |       // Should redirect to login
  77  |       await expect(page).toHaveURL(/.*\/login/);
  78  |     }
  79  | 
  80  |     await takeScreenshot(page, '04-auth-redirect');
  81  |   });
  82  | 
  83  |   test('should test responsive breakpoints', async () => {
  84  |     await page.goto(BASE_URL);
  85  |     await waitForNetworkIdle(page);
  86  | 
  87  |     // Mobile
  88  |     await page.setViewportSize({ width: 375, height: 667 });
  89  |     await takeScreenshot(page, '05-mobile');
  90  | 
  91  |     // Tablet
  92  |     await page.setViewportSize({ width: 768, height: 1024 });
  93  |     await takeScreenshot(page, '06-tablet');
  94  | 
  95  |     // Desktop
  96  |     await page.setViewportSize({ width: 1440, height: 900 });
  97  |     await takeScreenshot(page, '07-desktop');
  98  |   });
  99  | 
  100 |   test('should check for console errors', async () => {
  101 |     const errors: string[] = [];
  102 |     page.on('console', msg => {
  103 |       if (msg.type() === 'error') {
  104 |         errors.push(msg.text());
  105 |       }
  106 |     });
  107 |     page.on('pageerror', err => {
  108 |       errors.push(err.message);
  109 |     });
  110 | 
  111 |     await page.goto(BASE_URL);
  112 |     await waitForNetworkIdle(page);
  113 | 
  114 |     if (errors.length > 0) {
  115 |       console.log('Console errors detected:', errors);
  116 |     }
  117 |     // We don't fail the test on console errors for now, just log them
  118 |   });
  119 | 
  120 |   test('should navigate between public pages', async () => {
  121 |     await page.goto(`${BASE_URL}/signup`);
  122 |     await waitForNetworkIdle(page);
  123 | 
  124 |     // Check for signup content (h3 for CardTitle)
  125 |     await expect(page.locator('h3')).toContainText(/start your journey/i);
  126 | 
  127 |     // Click to login
  128 |     await page.click('a:has-text("Sign in"), a:has-text("Log in")');
  129 |     await waitForNetworkIdle(page);
  130 | 
  131 |     // Should be on login page
  132 |     await expect(page).toHaveURL(/.*\/login/);
  133 | 
  134 |     await takeScreenshot(page, '08-signup-to-login');
  135 |   });
  136 | 
  137 |   test('should check all public navigation links', async () => {
  138 |     await page.goto(`${BASE_URL}`);
  139 |     await waitForNetworkIdle(page);
  140 | 
  141 |     // Check that main navigation links are present and clickable
  142 |     const navLinks = [
  143 |       { text: 'Start Your Journey', url: '/signup' },
  144 |       { text: 'Explore GURIQ', url: '#' }, // anchor link
  145 |     ];
  146 | 
  147 |     for (const link of navLinks) {
  148 |       const element = page.locator(`a:has-text("${link.text}"), button:has-text("${link.text}")`);
  149 |       await expect(element.first()).toBeVisible();
  150 |     }
  151 | 
  152 |     await takeScreenshot(page, '09-nav-links');
  153 |   });
  154 | 
  155 |   test('should test protected routes redirect to login', async () => {
  156 |     const routes = ['/dashboard', '/roadmap', '/missions', '/progress', '/nova', '/profile'];
  157 | 
  158 |     for (const route of routes) {
> 159 |       await page.goto(`${BASE_URL}${route}`);
      |                  ^ Error: page.goto: net::ERR_CONNECTION_REFUSED at http://localhost:3000/dashboard
  160 |       await waitForNetworkIdle(page);
  161 |       await expect(page).toHaveURL(/.*\/login/);
  162 |       console.log(`  ✓ ${route} redirects to login`);
  163 |     }
  164 |   });
  165 | });
```