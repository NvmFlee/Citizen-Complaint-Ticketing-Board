// Original-element parity and rendered 3D animation behavior. No API/email tests.
const path = require('path');
const { execFileSync } = require('child_process');
const { chromium } = require(process.env.CCB_PLAYWRIGHT_MODULE || 'playwright');
const root = path.resolve(__dirname, '..');
const sessions = JSON.parse(execFileSync(path.join(root, '.venv', 'Scripts', 'python.exe'), [path.join(__dirname, 'browser_sessions.py')], { encoding: 'utf8' }));
const base = 'http://127.0.0.1:5000';
const cookie = role => [{ name: 'session', value: sessions[role], domain: '127.0.0.1', path: '/', httpOnly: true, sameSite: 'Lax' }];

async function assertVisible(page, selector) {
  const item = page.locator(selector).first();
  if (!(await item.count())) throw new Error('Original element missing: ' + selector);
  await item.scrollIntoViewIfNeeded();
  await page.waitForTimeout(850);
  if (!(await item.isVisible()) || Number(await item.evaluate(el => getComputedStyle(el).opacity)) < .98) throw new Error('Original element did not become visible: ' + selector);
}

const kinds = ['hero', 'ribbon', 'hourglass'];
const sceneSelector = kind => `[data-3d="${kind}"]`;
async function sceneState(page, kind, value) {
  await page.waitForFunction(({ selector, value }) => document.querySelector(selector)?.dataset['3dState'] === value, { selector: sceneSelector(kind), value }, { timeout: 10000 });
}
async function compareFrames(page, kind, moving) {
  // WebGL's drawing buffer may be cleared between frames; capture visible pixels.
  const canvas = page.locator(sceneSelector(kind) + ' canvas');
  const first = await canvas.screenshot();
  await page.waitForTimeout(650);
  const second = await canvas.screenshot();
  if (moving === first.equals(second)) throw new Error(`${kind}: ${moving ? 'animation did not change' : 'paused/static frame changed'}.`);
}

let browser;
(async () => {
  browser = await chromium.launch({ channel: 'msedge', headless: true });
  const errors = [];
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const page = await context.newPage();
  page.on('pageerror', error => errors.push(error.message));
  const response = await page.goto(base, { waitUntil: 'networkidle' });
  const originalHTML = await response.text();
  const expected = [...originalHTML.matchAll(/<(?:strong|span)[^>]*\bdata-count[^>]*>([\d.,]+)/g)].map(match => match[1]);
  for (const kind of kinds) {
    await page.locator(sceneSelector(kind)).scrollIntoViewIfNeeded();
    await sceneState(page, kind, 'running');
    if (await page.locator(sceneSelector(kind)).getAttribute('data-renderer') !== 'webgl') throw new Error(kind + ' did not render actual 3D geometry.');
    await compareFrames(page, kind, true);
    const panel = kind === 'hero' ? page.locator('.hero') : kind === 'ribbon' ? page.locator('.journey-motion') : page.locator('.home-cta');
    await panel.screenshot({ path: path.join(root, 'tmp', 'screenshots', `desktop-motion-${kind}.png`) });
  }
  await sceneState(page, 'hero', 'paused');
  if (await page.locator(sceneSelector('hero')).getAttribute('data-3d-reason') !== 'offscreen') throw new Error('Offscreen hero kept running.');
  await page.locator('[data-journey-stage]').scrollIntoViewIfNeeded();
  const activeStep = await page.locator('[data-journey-stage]').getAttribute('data-active-step');
  await page.waitForFunction(previous => document.querySelector('[data-journey-stage]').dataset.activeStep !== previous, activeStep, { timeout: 6000 });
  for (const selector of ['.hero-tag', '.hero-dashboard', '.hero-panel-stats', '.coverage-strip', '#how-it-works .steps-grid', '#features .feature-grid', '.home-cta', '.sidebar-help']) {
    if (selector === '.sidebar-help') continue; // The sidebar belongs to authenticated pages.
    await assertVisible(page, selector);
  }
  if (await page.locator('#features .feature-card').count() !== 3) throw new Error('Original feature cards missing.');
  if (await page.locator('.steps-grid article').count() !== 3) throw new Error('Original reporting steps missing.');
  const counters = page.locator('[data-count]');
  if (await counters.count() !== expected.length) throw new Error('Counter count differs from the original server response.');
  for (let i = 0; i < await counters.count(); i++) {
    await counters.nth(i).scrollIntoViewIfNeeded();
    await page.waitForTimeout(1100);
    if ((await counters.nth(i).textContent()).trim() !== expected[i]) throw new Error('Counter did not restore its actual database value.');
  }
  const toggle = page.locator('[data-motion-toggle]');
  await toggle.click();
  if (await toggle.getAttribute('aria-pressed') !== 'true') throw new Error('Pause toggle did not update.');
  for (const kind of kinds) {
    await page.locator(sceneSelector(kind)).scrollIntoViewIfNeeded();
    await sceneState(page, kind, 'paused');
    await compareFrames(page, kind, false);
  }
  const pausedStep = await page.locator('[data-journey-stage]').getAttribute('data-active-step');
  await page.locator('[data-journey-stage]').scrollIntoViewIfNeeded();
  await page.waitForTimeout(4200);
  if (await page.locator('[data-journey-stage]').getAttribute('data-active-step') !== pausedStep) throw new Error('Paused card stage kept cycling.');
  await page.reload({ waitUntil: 'networkidle' });
  if (!(await page.evaluate(() => document.documentElement.classList.contains('motion-off')))) throw new Error('Motion preference did not persist.');
  await page.locator('[data-motion-toggle]').click();
  await page.evaluate(() => window.scrollTo(0, 0));
  await sceneState(page, 'hero', 'running');
  await compareFrames(page, 'hero', true);

  const reduced = await browser.newContext({ viewport: { width: 390, height: 844 }, reducedMotion: 'reduce' });
  const mobile = await reduced.newPage();
  mobile.on('pageerror', error => errors.push(error.message));
  await mobile.goto(base, { waitUntil: 'networkidle' });
  for (const kind of kinds) {
    await mobile.locator(sceneSelector(kind)).scrollIntoViewIfNeeded();
    await sceneState(mobile, kind, 'static');
    await compareFrames(mobile, kind, false);
    const panel = kind === 'hero' ? mobile.locator('.hero') : kind === 'ribbon' ? mobile.locator('.journey-motion') : mobile.locator('.home-cta');
    await panel.screenshot({ path: path.join(root, 'tmp', 'screenshots', `mobile-motion-${kind}.png`) });
  }
  if (!(await mobile.locator('[data-motion-toggle]').isDisabled())) throw new Error('Reduced motion control should explain the device preference.');
  for (const selector of ['.hero-dashboard', '.coverage-strip', '#features .feature-grid', '.home-cta']) await assertVisible(mobile, selector);

  await reduced.addCookies(cookie('citizen'));
  await mobile.goto(base + '/portal', { waitUntil: 'networkidle' });
  for (const selector of ['.stats-grid', '.action-card', '.mini-panel', '.community-cards']) await assertVisible(mobile, selector);
  await mobile.locator('#menu-toggle').click();
  await assertVisible(mobile, '.sidebar-help');
  await mobile.keyboard.press('Escape');
  await mobile.goto(base + '/complaints/new', { waitUntil: 'networkidle' });
  for (const selector of ['.form-grid', '#complaint-map', '#locate-button', '.priority-scale', '.form-aside .emergency-card']) await assertVisible(mobile, selector);
  await mobile.goto(base + '/complaints/CCB-2026-00001', { waitUntil: 'networkidle' });
  await assertVisible(mobile, '.score-factors');

  await reduced.addCookies(cookie('superadmin'));
  await mobile.goto(base + '/admin/', { waitUntil: 'networkidle' });
  for (const selector of ['.stats-grid', '.brief-panel', '.chart-panel canvas', '.urgent-strip']) await assertVisible(mobile, selector);
  await mobile.screenshot({ path: path.join(root, 'tmp', 'screenshots', 'mobile-original-elements-motion.png'), fullPage: true });

  const fallback = await browser.newContext({ viewport: { width: 390, height: 844 }, reducedMotion: 'reduce' });
  await fallback.addInitScript(() => {
    const getContext = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (kind, ...args) {
      return /^webgl/.test(kind) ? null : getContext.call(this, kind, ...args);
    };
  });
  const fallbackPage = await fallback.newPage();
  fallbackPage.on('pageerror', error => errors.push(error.message));
  await fallbackPage.goto(base, { waitUntil: 'networkidle' });
  for (const kind of kinds) {
    await sceneState(fallbackPage, kind, 'static');
    if (await fallbackPage.locator(sceneSelector(kind)).getAttribute('data-renderer') !== 'canvas2d') throw new Error(kind + ' WebGL fallback is missing.');
  }
  if (!(await fallbackPage.locator('.hero-dashboard').isVisible())) throw new Error('WebGL fallback hid core content.');

  const staticContext = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1440, height: 1000 } });
  const staticPage = await staticContext.newPage();
  await staticPage.goto(base);
  for (const selector of ['.hero-dashboard', '.coverage-strip', '#features .feature-grid', '.home-cta']) {
    if (!(await staticPage.locator(selector).isVisible())) throw new Error('No-JavaScript content fallback is missing.');
  }
  if (errors.length) throw new Error(errors.join('; '));
  console.log('Passed: three moving WebGL scenes, card cycling, offscreen pause, exact counters, pause/resume persistence, reduced-motion static scenes, WebGL/no-JS fallbacks, and original home/citizen/admin/form/priority elements.');
  await browser.close();
})().catch(error => { console.error(error.stack); process.exitCode = 1; }).finally(async () => { await browser?.close(); });
