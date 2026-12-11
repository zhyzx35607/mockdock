const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('/data/factory-workspaces/auto-20261128-mockdock-har-import/tests/browser/node_modules/playwright');

const workspace = '/data/factory-workspaces/auto-20261128-mockdock-har-import';
const harPath = path.join(workspace, '.tasktmp/browser-capture.har');
const browserPath = '/root/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome';

async function main() {
  const captureContext = await chromium.launchPersistentContext(path.join(workspace, '.tasktmp/capture-profile'), {
    headless: true,
    executablePath: browserPath,
    args: ['--no-sandbox'],
    recordHar: { path: harPath, mode: 'full', content: 'embed', urlFilter: '**/api/**' },
  });
  await captureContext.setExtraHTTPHeaders({ Authorization: 'Bearer AUTHORIZATION_SENTINEL' });
  await captureContext.addCookies([{ name: 'client_session', value: 'COOKIE_SENTINEL', domain: '127.0.0.1', path: '/' }]);
  const capturePage = await captureContext.newPage();
  await capturePage.goto('http://127.0.0.1:18091/');
  await capturePage.waitForFunction(() => document.body.dataset.captureStatus === '206,204,201');
  await captureContext.close();

  const harText = fs.readFileSync(harPath, 'utf8');
  const har = JSON.parse(harText);
  const entries = har.log.entries;
  assert.equal(entries.length, 3, 'HAR should include three /api requests');
  assert(entries.some(entry => entry.request.url.includes('/api/products?category=coffee')));
  assert(entries.some(entry => entry.request.url.endsWith('/api/no-body')));
  assert(entries.some(entry => entry.request.method === 'POST' && entry.request.url.endsWith('/api/items')));
  assert(harText.includes('AUTHORIZATION_SENTINEL'));
  assert(harText.includes('COOKIE_SENTINEL'));
  assert(harText.includes('SET_COOKIE_SENTINEL'));
  console.log('browser HAR captured', entries.map(entry => `${entry.request.method} ${new URL(entry.request.url).pathname} ${entry.response.status}`).join('; '));

  const appContext = await chromium.launchPersistentContext(path.join(workspace, '.tasktmp/app-profile'), {
    headless: true,
    executablePath: browserPath,
    args: ['--no-sandbox'],
  });
  const appPage = await appContext.newPage();
  await appPage.goto('http://127.0.0.1:18092/');
  await appPage.locator('#import-tab').click();
  await appPage.locator('#har-file').setInputFiles(harPath);
  await appPage.locator('#har-preview-button').click();
  await appPage.waitForFunction(() => document.querySelector('#har-status').textContent.includes('缺少响应正文'));
  const previewText = await appPage.locator('#har-entries').innerText();
  assert(previewText.includes('/api/products'));
  assert(previewText.includes('/api/items'));
  assert(previewText.includes('/api/no-body'));
  assert(previewText.includes('HAR 未包含响应正文'));
  const noBodyCheckbox = appPage.locator('#har-entries tr').filter({ hasText: '/api/no-body' }).locator('input[type="checkbox"]');
  assert.equal(await noBodyCheckbox.isDisabled(), true);
  const bodyCheckboxes = appPage.locator('#har-entries input[type="checkbox"]:not(:disabled)');
  assert.equal(await bodyCheckboxes.count(), 2);
  await appPage.locator('#har-save-button').click();
  await appPage.waitForFunction(() => document.querySelector('#har-status').textContent.includes('路由已保存'));
  console.log('browser UI previewed all entries, disabled the missing-body row, and saved two routes');
  await appContext.close();
}

main().catch(error => {
  console.error(error);
  process.exit(1);
});
