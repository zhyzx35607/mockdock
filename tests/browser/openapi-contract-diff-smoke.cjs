const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const { chromium } = require('playwright');

(async () => {
  const root = path.resolve(__dirname, '../..');
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
  try {
    const page = await browser.newPage({ acceptDownloads: true });
    const pageErrors = [];
    page.on('pageerror', error => pageErrors.push(error.message));
    await page.goto(process.env.MOCKDOCK_URL || 'http://127.0.0.1:18931/', { waitUntil: 'networkidle' });
    await page.getByRole('button', { name: '版本对比' }).click();
    await page.locator('#comparison-before').setInputFiles(path.join(root, 'tests/fixtures/openapi-contract-diff-browser-before.yaml'));
    await page.locator('#comparison-after').setInputFiles(path.join(root, 'tests/fixtures/openapi-contract-diff-browser-after.json'));
    await page.getByRole('button', { name: '开始对比' }).click();
    await page.locator('#comparison-status').getByText(/对比完成/).waitFor();

    const changes = page.locator('#comparison-changes .diff-change');
    const total = await changes.count();
    assert.equal(total, 5, 'all five fixture changes are displayed');
    assert((await page.locator('#comparison-changes').innerText()).includes('GET /api/profile'));

    await page.locator('#comparison-type').selectOption('removed');
    await page.locator('#comparison-query').fill('/api/profile');
    const filtered = page.locator('#comparison-changes .diff-change');
    assert.equal(await filtered.count(), 1, 'status and interface filters leave one row');
    assert.match(await filtered.first().innerText(), /删除/);

    const downloadPromise = page.waitForEvent('download');
    await page.locator('#download-openapi-diff').click();
    const download = await downloadPromise;
    assert.equal(download.suggestedFilename(), 'openapi-diff-report.json');
    const report = JSON.parse(await fs.readFile(await download.path(), 'utf8'));
    assert.equal(report.total_changes, 5);
    assert.equal(report.matching_changes, 1);
    assert.equal(report.changes[0].path, '/api/profile');
    assert.equal(report.filters_applied.status, 'removed');
    assert.equal(report.filters_applied.query, '/api/profile');

    await filtered.first().getByRole('button', { name: '查看接口详情' }).click();
    await page.locator('#detail .subtitle').getByText('GET /api/profile').waitFor();
    assert.equal(await page.locator('#routes-page').evaluate(node => node.hidden), false);
    assert.deepEqual(pageErrors, []);
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
