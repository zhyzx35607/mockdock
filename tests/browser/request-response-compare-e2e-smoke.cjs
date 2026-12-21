const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const baseUrl = process.env.MOCKDOCK_BASE_URL;
const screenshotPath = process.env.MOCKDOCK_SCREENSHOT;
const browserExecutable = process.env.MOCKDOCK_BROWSER_EXECUTABLE;

async function readRequestHistory() {
  const response = await fetch(`${baseUrl}/_mockdock/request-log`);
  assert.equal(response.status, 200, 'request history is readable');
  const payload = await response.json();
  assert(Array.isArray(payload.requests), 'request history contains a request list');
  return payload.requests;
}

function requestIdSet(requests) {
  return requests.map(request => String(request.id)).sort();
}

(async () => {
  assert(baseUrl, 'MOCKDOCK_BASE_URL must point to the running Mockdock service');
  assert(screenshotPath, 'MOCKDOCK_SCREENSHOT must point to the browser artifact path');
  assert(browserExecutable, 'MOCKDOCK_BROWSER_EXECUTABLE must point to a system browser');
  assert(fs.existsSync(browserExecutable), `system browser does not exist: ${browserExecutable}`);
  let browser;
  const pageErrors = [];
  const consoleErrors = [];
  const serverErrors = [];

  try {
    const originalRequests = await readRequestHistory();
    assert.equal(originalRequests.length, 2, 'exactly two real HTTP requests were seeded');
    const originalIds = requestIdSet(originalRequests);
    const expectedByPath = new Map(originalRequests.map(request => [request.path, request]));
    assert(expectedByPath.has('/api/compare/fast'));
    assert(expectedByPath.has('/api/compare/slow'));

    browser = await chromium.launch({
      headless: true,
      executablePath: browserExecutable,
      args: ['--no-sandbox'],
    });
    const page = await browser.newPage();
    page.on('pageerror', error => pageErrors.push(error.message));
    page.on('console', message => {
      if (message.type() === 'error') consoleErrors.push(message.text());
    });
    page.on('response', response => {
      if (response.status() >= 500) {
        serverErrors.push(`${response.status()} ${response.url()}`);
      }
    });

    await page.goto(`${baseUrl}/`, { waitUntil: 'domcontentloaded' });
    await page.locator('#request-log-tab').click();
    await page.waitForFunction(() =>
      document.querySelectorAll('#request-log-list .request-record').length === 2
    );

    const rowFor = path => page.locator('#request-log-list .request-record-row')
      .filter({ has: page.locator('.request-record-path', { hasText: path }) });
    const selectRecord = async path => {
      const row = rowFor(path);
      await row.waitFor();
      await row.locator('.request-record-compare-select').click();
    };

    await selectRecord('/api/compare/fast');
    await page.locator('#request-log-compare-status').getByText('已选择 1/2 条请求').waitFor();
    await selectRecord('/api/compare/slow');
    await page.locator('#request-log-compare-status').getByText('已选择 2/2 条请求').waitFor();
    const compareButton = page.locator('#request-log-compare-button');
    assert.equal(await compareButton.isDisabled(), false, 'comparison is enabled after two selections');
    await compareButton.click();

    const comparisonView = page.locator('#request-log-compare-view');
    await comparisonView.waitFor({ state: 'visible' });
    const results = page.locator('#request-log-compare-results');
    await results.waitFor({ state: 'visible' });
    const columns = results.locator('.request-log-compare-column');
    assert.equal(await columns.count(), 2, 'comparison shows both real response snapshots');
    const fastColumn = columns.filter({ hasText: '/api/compare/fast' });
    const slowColumn = columns.filter({ hasText: '/api/compare/slow' });
    await fastColumn.waitFor();
    await slowColumn.waitFor();
    assert.match(await fastColumn.innerText(), /响应状态：HTTP 202/);
    assert.match(await slowColumn.innerText(), /响应状态：HTTP 409/);

    const durationFrom = async column => {
      const text = await column.locator('p').nth(1).innerText();
      const match = text.match(/响应耗时：([0-9]+) ms/);
      assert(match, `response duration is displayed: ${text}`);
      return Number(match[1]);
    };
    const fastDuration = await durationFrom(fastColumn);
    const slowDuration = await durationFrom(slowColumn);
    assert(slowDuration - fastDuration >= 150, 'comparison displays distinct response durations');

    const removedLines = await fastColumn.locator('.request-log-compare-line.removed').allTextContents();
    const addedLines = await slowColumn.locator('.request-log-compare-line.added').allTextContents();
    assert.deepEqual(removedLines, ['  "case": "fast",', '  "accepted": true']);
    assert.deepEqual(addedLines, ['  "case": "slow",', '  "error": "conflict"']);

    const resolvedScreenshotPath = path.resolve(screenshotPath);
    fs.mkdirSync(path.dirname(resolvedScreenshotPath), { recursive: true });
    await page.screenshot({ path: resolvedScreenshotPath, fullPage: true });
    const screenshot = fs.readFileSync(resolvedScreenshotPath);
    assert(screenshot.subarray(0, 8).equals(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10])),
      'comparison screenshot is a valid PNG');
    assert(screenshot.length > 1000, 'comparison screenshot contains the rendered result');

    const afterComparison = await readRequestHistory();
    assert.equal(afterComparison.length, originalRequests.length, 'comparison does not add history records');
    assert.deepEqual(requestIdSet(afterComparison), originalIds, 'comparison preserves the original history IDs');

    const clearResponse = await page.evaluate(async () => {
      const response = await fetch('/_mockdock/request-log', { method: 'DELETE' });
      return { status: response.status, body: await response.json() };
    });
    assert.equal(clearResponse.status, 200, `real history DELETE succeeds: ${JSON.stringify(clearResponse.body)}`);
    await page.waitForFunction(() =>
      document.querySelectorAll('#request-log-list .request-record').length === 0
      && document.querySelector('#request-log-status')?.textContent.includes('最近 0 条记录')
    );
    assert.equal(await compareButton.isDisabled(), false, 'stale selection remains retryable after refresh');
    await compareButton.click();
    await page.locator('#request-log-compare-status').getByText('所选记录已不存在').waitFor();
    assert.match(await page.locator('#request-log-compare-status').innerText(), /请重新选择后再比较/);
    assert.deepEqual(await readRequestHistory(), [], 'the explicit DELETE leaves history empty');

    assert.deepEqual(pageErrors, [], 'browser page has no uncaught errors');
    assert.deepEqual(consoleErrors, [], 'browser console has no errors');
    assert.deepEqual(serverErrors, [], 'browser receives no HTTP 5xx responses');
    console.log('Request-response comparison browser smoke passed.');
  } finally {
    if (browser) await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
