// Read-only desktop/mobile checks against the locally running project.
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');
const { chromium } = require(process.env.CCB_PLAYWRIGHT_MODULE || 'playwright');
const root = path.resolve(__dirname, '..');
const output = path.join(root, 'tmp', 'screenshots');
fs.mkdirSync(output, { recursive: true });
const sessions = JSON.parse(execFileSync(path.join(root, '.venv', 'Scripts', 'python.exe'), [path.join(__dirname, 'browser_sessions.py')], { encoding: 'utf8' }));
(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const results = [];
  const routes = { public: ['/', '/auth/login', '/auth/register', '/area-reports'], citizen: ['/portal', '/my-complaints', '/complaints/new', '/complaints/CCB-2026-00001', '/notifications'], superadmin: ['/admin/', '/admin/complaints', '/admin/report', '/superadmin/overview', '/superadmin/approvals', '/superadmin/areas', '/superadmin/activity'] };
  for (const [size, viewport] of Object.entries({ desktop: { width: 1440, height: 1000 }, mobile: { width: 390, height: 844 } })) {
    for (const [role, urls] of Object.entries(routes)) {
      // Capture complete layouts deterministically; motion is checked separately.
      const context = await browser.newContext({ viewport, deviceScaleFactor: 1, reducedMotion: 'reduce' });
      if (sessions[role]) await context.addCookies([{ name: 'session', value: sessions[role], domain: '127.0.0.1', path: '/', httpOnly: true, sameSite: 'Lax' }]);
      const page = await context.newPage();
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      for (const url of urls) {
        const response = await page.goto('http://127.0.0.1:5000' + url, { waitUntil: 'networkidle', timeout: 30000 });
        await page.evaluate(() => document.fonts.ready);
        const dimensions = await page.evaluate(() => ({ width: window.innerWidth, scroll: document.documentElement.scrollWidth }));
        const name = `${size}-${role}-${url === '/' ? 'home' : url.replaceAll('/', '-').replace(/^-|-$/g, '')}`;
        await page.screenshot({ path: path.join(output, name + '.png'), fullPage: true });
        const result = { size, role, url, status: response.status(), overflow: dimensions.scroll > dimensions.width + 1, jsErrors: [...errors] };
        results.push(result);
        console.log(JSON.stringify(result));
      }
      await context.close();
    }
  }
  fs.writeFileSync(path.join(output, 'results.json'), JSON.stringify(results, null, 2));
  await browser.close();
  if (results.some(r => r.status !== 200 || r.overflow || r.jsErrors.length)) process.exitCode = 1;
})().catch(error => { console.error(error.message); process.exitCode = 1; });
