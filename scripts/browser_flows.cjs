// Browser form checks mutate only the isolated workflow database on port 5001.
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');
const { chromium } = require(process.env.CCB_PLAYWRIGHT_MODULE || 'playwright');
const root = path.resolve(__dirname, '..');
const python = path.join(root, '.venv', 'Scripts', 'python.exe');
const sessions = JSON.parse(execFileSync(python, [path.join(__dirname, 'browser_sessions.py')], { encoding: 'utf8' }));
const output = path.join(root, 'tmp', 'screenshots');
fs.mkdirSync(output, { recursive: true });
const base = 'http://127.0.0.1:5001';
const cookie = role => [{ name: 'session', value: sessions[role], domain: '127.0.0.1', path: '/', httpOnly: true, sameSite: 'Lax' }];
const originalTitle = 'Browser test: broken corridor light';
const originalDescription = 'SAMPLE BROWSER TEST: The corridor light is broken and needs repair. This report is in an isolated test database.';
const editedTitle = 'Browser test: broken north corridor light';
const editedDescription = 'SAMPLE BROWSER TEST UPDATED: The north corridor light is broken and its exposed wires need urgent inspection. This report is in an isolated test database.';
const image = Buffer.from(execFileSync(python, ['-c', "from io import BytesIO; from PIL import Image; import base64; b=BytesIO(); Image.new('RGB',(8,8),(110,130,220)).save(b,'PNG'); print(base64.b64encode(b.getvalue()).decode())"], { encoding: 'utf8' }).trim(), 'base64');
const replacementImage = Buffer.from(execFileSync(python, ['-c', "from io import BytesIO; from PIL import Image; import base64; b=BytesIO(); Image.new('RGB',(8,8),(190,100,130)).save(b,'PNG'); print(base64.b64encode(b.getvalue()).decode())"], { encoding: 'utf8' }).trim(), 'base64');

async function capture(page, name) {
  await page.evaluate(() => { document.activeElement?.blur(); window.scrollTo({ top: 0, behavior: 'instant' }); });
  await page.waitForTimeout(100);
  const dimensions = await page.evaluate(() => ({ width: innerWidth, scroll: document.documentElement.scrollWidth }));
  if (dimensions.scroll > dimensions.width + 1) throw new Error('Horizontal overflow on ' + page.url());
  await page.screenshot({ path: path.join(output, name + '.png'), fullPage: true });
}
async function detailState(page, expected) {
  const value = await page.locator('.detail-heading .status').textContent();
  if (value.trim() !== expected) throw new Error('Unexpected complaint status: ' + value);
}

async function primaryTheme(page, button) {
  await page.mouse.move(0, 0);
  await page.waitForTimeout(250);
  const normal = await button.evaluate(el => ({ background: getComputedStyle(el).backgroundColor, color: getComputedStyle(el).color }));
  if (normal.background !== 'rgb(169, 197, 255)' || normal.color !== 'rgb(16, 22, 43)') throw new Error('Primary button does not use the ice-blue fill/dark labels.');
  await button.hover();
  await page.waitForTimeout(250);
  if (await button.evaluate(el => getComputedStyle(el).backgroundColor) !== 'rgb(196, 215, 255)') throw new Error('Primary button hover shade is missing.');
  await page.keyboard.press('Tab');
  await button.focus();
  if (await button.evaluate(el => getComputedStyle(el).outlineWidth) !== '2px') throw new Error('Primary button keyboard focus is missing.');
}

let browser;
(async () => {
  browser = await chromium.launch({ channel: 'msedge', headless: true });
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, reducedMotion: 'reduce' });
  await context.addCookies(cookie('citizen'));
  const page = await context.newPage();
  const errors = []; page.on('pageerror', e => errors.push(e.message));
  await page.goto(base + '/portal');
  await page.locator('#menu-toggle').click();
  if (await page.locator('#menu-toggle').getAttribute('aria-expanded') !== 'true') throw new Error('Mobile menu did not open.');
  await page.keyboard.press('Escape');
  if (await page.locator('#menu-toggle').getAttribute('aria-expanded') !== 'false') throw new Error('Escape did not close the menu.');
  await page.goto(base + '/complaints/new', { waitUntil: 'networkidle' });
  if (!(await page.locator('#campus-field').isVisible())) throw new Error('Campus parts are not available for ABES.');
  const other = await page.locator('#area-select option').evaluateAll(options => options.find(option => option.textContent === 'Crossings Republik').value);
  await page.locator('#area-select').selectOption(other);
  if (await page.locator('#campus-field').isVisible()) throw new Error('Campus field remained visible outside campus.');
  const campus = await page.locator('#area-select option').evaluateAll(options => options.find(option => option.textContent === 'ABES Campus').value);
  await page.locator('#area-select').selectOption(campus);
  const part = await page.locator('#campus-select option').evaluateAll(options => options.find(option => option.value && !option.hidden)?.value);
  if (part) await page.locator('#campus-select').selectOption(part);
  await page.locator('[name=category]').selectOption('Street Lighting');
  await page.locator('[name=title]').fill(originalTitle);
  await page.locator('#description').fill(originalDescription);
  await page.locator('#latitude').evaluate(el => { el.value = '28.635500'; });
  await page.locator('#longitude').evaluate(el => { el.value = '77.439000'; });
  await page.locator('#photos').setInputFiles({ name: 'workflow-before.png', mimeType: 'image/png', buffer: image });
  await page.locator('[name=accurate]').check();
  await primaryTheme(page, page.getByRole('button', { name: 'Submit complaint' }));
  await page.getByRole('button', { name: 'Submit complaint' }).click();
  await page.waitForURL(/\/complaints\/CCB-\d{4}-\d+$/);
  const ticketUrl = page.url();
  const ticket = ticketUrl.split('/').pop();
  if (!(await page.getByText('KEYWORD ASSESSMENT', { exact: true }).isVisible())) throw new Error('Submitted complaint has no fallback assessment.');
  await detailState(page, 'Submitted');
  const reportedAt = await page.locator('.detail-heading p').textContent();
  const historyCount = await page.locator('.timeline li').count();
  const firstPhoto = await page.locator('.photo-card img').first().getAttribute('src');
  const firstPhotoResponse = await page.request.get(base + firstPhoto);
  const firstPhotoBytes = await firstPhotoResponse.body();

  await page.getByRole('link', { name: 'Edit complaint', exact: true }).click();
  await page.waitForURL(ticketUrl + '/edit');
  for (const [name, expected] of Object.entries({ title: originalTitle, description: originalDescription, area_id: campus, category: 'Street Lighting', latitude: '28.6355', longitude: '77.439' })) {
    const value = await page.locator(`#complaint-form [name="${name}"]`).inputValue();
    if (['latitude', 'longitude'].includes(name) ? Number(value) !== Number(expected) : value !== expected) throw new Error('Edit form did not preserve ' + name + '.');
  }
  if (part && await page.locator('#campus-select').inputValue() !== part) throw new Error('Edit form did not preserve campus selection.');
  const mapBox = await page.locator('#complaint-map').boundingBox();
  const markerBox = await page.locator('#complaint-map .leaflet-marker-icon').boundingBox();
  if (!mapBox || !markerBox || markerBox.x < mapBox.x || markerBox.x + markerBox.width > mapBox.x + mapBox.width || markerBox.y < mapBox.y || markerBox.y + markerBox.height > mapBox.y + mapBox.height) throw new Error('Saved location marker lies outside the mobile edit map.');
  if (await page.locator('[name=accurate]').isChecked()) throw new Error('Editing must require a fresh accuracy confirmation.');
  if (await page.locator('[name=remove_photo_ids]').count() !== 1) throw new Error('Before-photo removal is missing from the edit form.');
  await page.locator('[name=title]').fill(editedTitle);
  await page.locator('#description').fill(editedDescription);
  await page.locator('[name=remove_photo_ids]').check();
  await page.locator('#photos').setInputFiles({ name: 'workflow-replacement.png', mimeType: 'image/png', buffer: replacementImage });
  await capture(page, 'mobile-owner-edit-complaint');
  await page.setViewportSize({ width: 1440, height: 1000 });
  await capture(page, 'desktop-owner-edit-complaint');
  await page.setViewportSize({ width: 390, height: 844 });
  await page.locator('[name=accurate]').check();
  await page.getByRole('button', { name: 'Save changes', exact: true }).click();
  await page.waitForURL(ticketUrl);
  if (await page.locator('.detail-heading h1').textContent() !== editedTitle) throw new Error('Edited title did not save.');
  if (await page.locator('.complaint-description').textContent() !== editedDescription) throw new Error('Edited description did not save.');
  await detailState(page, 'Submitted');
  if (await page.locator('.detail-heading p').textContent() !== reportedAt) throw new Error('Editing changed the original submission time/location/category.');
  if (await page.locator('.timeline li').count() <= historyCount) throw new Error('Editing did not add a progress-history record.');
  if (await page.locator('.photo-card img').count() !== 1) throw new Error('Photo replacement did not save exactly one image.');
  const replacementUrl = await page.locator('.photo-card img').first().getAttribute('src');
  const replacementResponse = await page.request.get(base + replacementUrl);
  if (!replacementResponse.ok() || firstPhotoBytes.equals(await replacementResponse.body())) throw new Error('Photo replacement did not change the stored image.');
  if (!(await page.getByText('KEYWORD ASSESSMENT', { exact: true }).isVisible())) throw new Error('Editing lost the priority assessment.');
  await capture(page, 'mobile-owner-edited-complaint');

  await page.getByRole('link', { name: 'Delete complaint', exact: true }).click();
  await page.waitForURL(ticketUrl + '/delete');
  if (await page.locator('[name=confirm_delete]').isChecked()) throw new Error('Deletion confirmation should start unchecked.');
  await capture(page, 'mobile-owner-delete-confirmation');
  await page.getByRole('button', { name: 'Delete complaint', exact: true }).click();
  if (page.url() !== ticketUrl + '/delete') throw new Error('An unchecked deletion confirmation submitted.');
  await page.getByRole('link', { name: 'Cancel', exact: true }).click();
  await page.waitForURL(ticketUrl);
  if (await page.locator('.detail-heading h1').textContent() !== editedTitle) throw new Error('Cancel deletion changed the complaint.');

  // Find a community ticket absent from the citizen's own complaint list.
  await page.goto(base + '/my-complaints', { waitUntil: 'networkidle' });
  const owned = await page.locator('.complaint-row').evaluateAll(rows => rows.map(row => row.getAttribute('href')));
  await page.goto(base + '/community', { waitUntil: 'networkidle' });
  const foreign = await page.locator('.complaint-row').evaluateAll((rows, owned) => rows.map(row => row.getAttribute('href')).find(href => !owned.includes(href)), owned);
  if (foreign) {
    await page.goto(base + foreign, { waitUntil: 'networkidle' });
    if (await page.getByRole('link', { name: 'Edit complaint', exact: true }).count() || await page.getByRole('link', { name: 'Delete complaint', exact: true }).count()) throw new Error('Another reporter exposes owner-management controls.');
    for (const action of ['edit', 'delete']) {
      const denied = await page.request.get(base + foreign + '/' + action);
      if (![403, 404].includes(denied.status())) throw new Error('Another reporter management route was accessible.');
    }
  }

  await context.addCookies(cookie('superadmin'));
  await page.goto(ticketUrl, { waitUntil: 'networkidle' });
  if (await page.getByRole('link', { name: 'Edit complaint', exact: true }).count() || await page.getByRole('link', { name: 'Delete complaint', exact: true }).count()) throw new Error('Admin page exposes citizen-management controls.');
  await page.locator('form[action$="/update"] select[name=status]').selectOption('in_progress');
  await page.locator('form[action$="/update"] textarea[name=note]').fill('The team has inspected the reported light and started work.');
  await page.getByRole('button', { name: 'Save update' }).click();
  await page.waitForLoadState('networkidle');
  await page.locator('form[action$="/update"] select[name=status]').selectOption('resolved');
  await page.locator('form[action$="/update"] textarea[name=note]').fill('The light is repaired. Please review and confirm the fix.');
  await page.getByRole('button', { name: 'Save update' }).click();
  await page.waitForLoadState('networkidle');
  await context.addCookies(cookie('citizen'));
  await page.goto(ticketUrl, { waitUntil: 'networkidle' });
  await page.getByRole('button', { name: 'Confirm fixed' }).click();
  await page.waitForLoadState('networkidle');
  if (!(await page.getByText('The complaint is closed. Thank you for confirming.').isVisible())) throw new Error('Citizen confirmation did not close the report.');
  await detailState(page, 'Closed');
  await capture(page, 'mobile-verified-complete-workflow');
  await page.getByRole('link', { name: 'Delete complaint', exact: true }).click();
  await page.waitForURL(ticketUrl + '/delete');
  await page.locator('[name=confirm_delete]').check();
  await page.getByRole('button', { name: 'Delete complaint', exact: true }).click();
  await page.waitForURL(base + '/my-complaints');
  if (await page.locator('.complaint-row').filter({ hasText: ticket }).count()) throw new Error('Deleted complaint remained in the citizen list.');
  const unavailable = await page.goto(ticketUrl, { waitUntil: 'networkidle' });
  if (unavailable.status() !== 404) throw new Error('Deleted complaint detail remained accessible.');
  if (errors.length) throw new Error(errors.join('; '));
  console.log('Passed: ice-blue primary/hover/focus states, mobile navigation/campus controls, submission, prefilled owner edit, photo replacement, preserved ticket/time/status, edit history/assessment, safe delete cancellation, owner/admin controls, full admin/citizen resolution, and confirmed deletion with CSRF enabled.');
})().catch(error => { console.error(error.stack); process.exitCode = 1; }).finally(async () => { await browser?.close(); });
