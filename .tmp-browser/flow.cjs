const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const { chromium } = require('./node_modules/playwright');

(async () => {
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
  try {
    const page = await browser.newPage({ acceptDownloads: true });
    const pageErrors = [];
    page.on('pageerror', error => pageErrors.push(error.message));
    await page.goto(process.env.MOCKDOCK_URL || 'http://127.0.0.1:18931/', { waitUntil: 'networkidle' });
    await page.getByRole('button', { name: '版本对比' }).click();
    await page.locator('#comparison-before').setInputFiles(path.resolve('.tmp-browser/openapi-v1.yaml'));
    await page.locator('#comparison-after').setInputFiles(path.resolve('.tmp-browser/openapi-v2.json'));
    await page.getByRole('button', { name: '开始对比' }).click();
    await page.locator('#comparison-status').getByText(/对比完成/).waitFor();

    const allCards = page.locator('#comparison-changes .diff-change');
    const total = await allCards.count();
    assert(total >= 5, `expected at least five detected changes, got ${total}`);
    assert((await page.locator('#comparison-changes').innerText()).includes('GET /api/profile'), 'removed interface is visible');

    await page.locator('#comparison-type').selectOption('removed');
    await page.locator('#comparison-query').fill('/api/profile');
    const filtered = page.locator('#comparison-changes .diff-change');
    assert.equal(await filtered.count(), 1, 'status and interface filters leave one row');
    const rowText = await filtered.first().innerText();
    assert.match(rowText, /GET \/api\/profile/);
    assert.match(rowText, /删除/);

    const downloadPromise = page.waitForEvent('download');
    await page.getByRole('button', { name: /下载当前差异报告|下载差异报告/ }).click();
    const download = await downloadPromise;
    assert.equal(download.suggestedFilename(), 'openapi-diff-report.json');
    const reportPath = await download.path();
    const reportText = await fs.readFile(reportPath, 'utf8');
    const report = JSON.parse(reportText);
    assert(report.total_changes >= 5, 'report retains full comparison total');
    assert.equal(report.matching_changes, 1);
    assert.equal(report.changes.length, 1, 'export contains only matching filtered change');
    assert.equal(report.changes[0].path, '/api/profile');
    assert.equal(report.changes[0].status, 'removed');
    assert.equal(report.filters_applied.status, 'removed');
    assert.equal(report.filters_applied.query, '/api/profile');
    await fs.writeFile('.tmp-browser/downloaded-report.json', reportText, 'utf8');

    await filtered.first().getByRole('button', { name: '查看接口详情' }).click();
    await page.locator('#detail .subtitle').getByText('GET /api/profile').waitFor();
    assert.equal(await page.locator('#routes-page').evaluate(node => node.hidden), false, 'jump opens loaded interface details');
    assert.deepEqual(pageErrors, [], `browser page errors: ${pageErrors.join('; ')}`);
    console.log(JSON.stringify({
      loadedFiles: ['openapi-v1.yaml', 'openapi-v2.json'],
      totalChanges: total,
      filteredChanges: await filtered.count(),
      exportedFilename: download.suggestedFilename(),
      exportedPath: '/api/profile',
      jumpDetail: await page.locator('#detail .subtitle').innerText(),
      pageErrors,
    }, null, 2));
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
