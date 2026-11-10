const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const BASE_URL = 'http://localhost:3005';
const SCREENS = [
  { route: '/', name: 'landing' },
  { route: '/dashboard', name: 'dashboard' },
  { route: '/roadmap', name: 'roadmap' },
  { route: '/missions', name: 'missions' },
  { route: '/progress', name: 'progress' },
  { route: '/achievements', name: 'achievements' },
  { route: '/content/skills', name: 'library' },
];

const VIEWPORTS = [
  { width: 1440, height: 900, suffix: '1440' },
  { width: 1280, height: 800, suffix: '1280' },
  { width: 768, height: 1024, suffix: '768' },
  { width: 390, height: 844, suffix: '390' },
];

async function captureScreenshots() {
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext();
  const page = await context.newPage();

  // First, navigate to login and set up auth
  await page.goto(`${BASE_URL}/login`);
  await page.waitForLoadState('networkidle');
  
  // Login with existing test account
  await page.fill('input[name="email"], input[id="email"]', 'testuser+guriq@gmail.com');
  await page.fill('input[name="password"], input[id="password"]', 'TestPass123!');
  await page.click('button[type="submit"]:has-text("Sign in")');
  await page.waitForLoadState('networkidle');
  await page.waitForTimeout(2000);

  for (const screen of SCREENS) {
    for (const viewport of VIEWPORTS) {
      await page.setViewportSize({ width: viewport.width, height: viewport.height });
      await page.goto(`${BASE_URL}${screen.route}`);
      await page.waitForLoadState('networkidle');
      await page.waitForTimeout(2000);

      const dir = path.join(__dirname, 'screenshots', 'phase21', screen.name);
      if (!fs.existsSync(dir)) {
        fs.mkdirSync(dir, { recursive: true });
      }

      const filename = `${screen.name}-${viewport.suffix}.png`;
      const filepath = path.join(dir, filename);
      
      await page.screenshot({ path: filepath, fullPage: true });
      console.log(`Captured: ${screen.name}/${filename}`);
    }
  }

  await browser.close();
  console.log('All screenshots captured!');
}

captureScreenshots().catch(console.error);
