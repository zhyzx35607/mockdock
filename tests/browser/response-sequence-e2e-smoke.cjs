const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require(process.env.MOCKDOCK_PLAYWRIGHT_MODULE || 'playwright');

const baseUrl = process.env.MOCKDOCK_BASE_URL;
const screenshotPath = process.env.MOCKDOCK_SCREENSHOT;
const configurationScreenshotPath = process.env.MOCKDOCK_CONFIGURATION_SCREENSHOT;
const progressScreenshotPath = process.env.MOCKDOCK_PROGRESS_SCREENSHOT;
const resetScreenshotPath = process.env.MOCKDOCK_RESET_SCREENSHOT;
const routePath = '/api/jobs/{jobId}';
const requestPath = '/api/jobs/job-482';
const temporaryFailure = {
  jobId: 'job-482',
  error: 'JOB_SERVICE_UNAVAILABLE',
  message: '作业状态暂时无法获取，请稍后重试。',
  retryable: true
};
const completed = {
  jobId: 'job-482',
  status: 'completed',
  result: {
    reportId: 'report-731',
    downloadUrl: '/api/reports/report-731'
  }
};

function requireEnvironment() {
  assert(baseUrl, 'MOCKDOCK_BASE_URL must point to the already-running Mockdock service');
  assert(screenshotPath, 'MOCKDOCK_SCREENSHOT must specify where to save the browser screenshot');
  assert(configurationScreenshotPath, 'MOCKDOCK_CONFIGURATION_SCREENSHOT must specify where to save the configuration screenshot');
  assert(progressScreenshotPath, 'MOCKDOCK_PROGRESS_SCREENSHOT must specify where to save the progress screenshot');
  assert(resetScreenshotPath, 'MOCKDOCK_RESET_SCREENSHOT must specify where to save the reset screenshot');
  const parsedBaseUrl = new URL(baseUrl);
  assert(['http:', 'https:'].includes(parsedBaseUrl.protocol), 'MOCKDOCK_BASE_URL must use HTTP or HTTPS');
}

async function waitForProgress(page, parts) {
  try {
    await page.waitForFunction(expected => {
      const text = document.querySelector('#ordered-playback-progress')?.textContent || '';
      return expected.every(part => text.includes(part));
    }, parts, { timeout: 5000 });
  } catch (error) {
    const current = await page.locator('#ordered-playback-progress').innerText();
    throw new Error(`${error.message}; current playback progress: ${current}`);
  }
}

async function saveScreenshot(page, destination = screenshotPath) {
  fs.mkdirSync(path.dirname(path.resolve(destination)), { recursive: true });
  await page.screenshot({ path: path.resolve(destination), fullPage: true });
}

async function sendViaPage(page, label, expectedStatus, expectedBody, expectedVariantId) {
  const responsePromise = page.waitForResponse(response => {
    const url = new URL(response.url());
    return url.pathname === requestPath && response.request().method() === 'GET';
  });
  await page.locator('#detail .actions button.send').click();
  const response = await responsePromise;
  assert.equal(response.status(), expectedStatus);
  assert.equal(response.headers()['x-mockdock-scenario-id'], expectedVariantId);
  assert.deepEqual(await response.json(), expectedBody);

  await page.waitForFunction(({ status, body }) => {
    const statusText = document.querySelector('#response-status')?.textContent || '';
    const bodyText = document.querySelector('#detail > section.response > pre')?.textContent || '';
    if (!statusText.startsWith(`${status} `)) return false;
    try {
      return JSON.stringify(JSON.parse(bodyText)) === JSON.stringify(body);
    } catch {
      return false;
    }
  }, { status: expectedStatus, body: expectedBody }, { timeout: 5000 });
  assert.match(await page.locator('#response-status').innerText(), new RegExp(`^${expectedStatus} `));
  assert.deepEqual(
    JSON.parse(await page.locator('#detail > section.response > pre').innerText()),
    expectedBody
  );
  const progress = await page.locator('#ordered-playback-progress').innerText();
  console.log(
    `${label} HTTP ${expectedStatus} variant=${expectedVariantId} ` +
    `body=${JSON.stringify(expectedBody)} progress=${JSON.stringify(progress)}`
  );
}

(async () => {
  requireEnvironment();
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
  let page;
  const pageErrors = [];
  const consoleErrors = [];
  const serverErrors = [];

  try {
    page = await browser.newPage();
    page.on('pageerror', error => pageErrors.push(error.message));
    page.on('console', message => {
      if (message.type() === 'error' && !message.text().includes('server responded with a status of 503')) {
        consoleErrors.push(message.text());
      }
    });
    page.on('response', response => {
      if (response.status() >= 500) {
        serverErrors.push({ status: response.status(), url: response.url() });
      }
    });

    await page.goto(new URL('/', baseUrl).href, { waitUntil: 'domcontentloaded' });
    await page.locator('#routes button.route').filter({ hasText: routePath }).click();
    await page.locator('#ordered-response-playback').waitFor();
    await page.locator('#ordered-playback-add-step').click();
    await page.locator('#ordered-playback-variant-0').selectOption('temporarily-unavailable');
    await page.locator('#ordered-playback-repeat-0').fill('2');
    await page.locator('#ordered-playback-add-step').click();
    await page.locator('#ordered-playback-variant-1').selectOption('completed');
    await page.locator('#ordered-playback-repeat-1').fill('1');
    await page.locator('#ordered-playback-mode').selectOption('hold');
    await page.locator('#ordered-playback-save').click();
    await page.locator('#ordered-playback-status').getByText('顺序播放已保存').waitFor();
    await waitForProgress(page, ['当前第 1 步 / 2', '本步已返回 0/2 次']);
    assert.equal(await page.locator('#ordered-playback-variant-0').inputValue(), 'temporarily-unavailable');
    assert.equal(await page.locator('#ordered-playback-repeat-0').inputValue(), '2');
    assert.equal(await page.locator('#ordered-playback-variant-1').inputValue(), 'completed');
    assert.equal(await page.locator('#ordered-playback-repeat-1').inputValue(), '1');
    assert.equal(await page.locator('#scenario-select').inputValue(), '');
    await saveScreenshot(page, configurationScreenshotPath);

    await page.locator('input[data-name="jobId"]').fill('job-482');
    await sendViaPage(page, 'attempt=1', 503, temporaryFailure, 'temporarily-unavailable');
    await waitForProgress(page, ['当前第 1 步 / 2', '本步已返回 1/2 次', '累计 1 次请求']);
    await saveScreenshot(page, progressScreenshotPath);
    await sendViaPage(page, 'attempt=2', 503, temporaryFailure, 'temporarily-unavailable');
    await waitForProgress(page, ['当前第 1 步 / 2', '本步已返回 2/2 次', '累计 2 次请求']);
    await sendViaPage(page, 'attempt=3', 200, completed, 'completed');
    await waitForProgress(page, ['当前第 2 步 / 2', '本步已返回 1/1 次', '累计 3 次请求']);
    await sendViaPage(page, 'attempt=4 held', 200, completed, 'completed');
    await waitForProgress(page, ['当前第 2 步 / 2', '本步已返回 1/1 次', '已保持最后一步', '累计 4 次请求']);

    await page.locator('#ordered-playback-reset').click();
    await page.locator('#ordered-playback-status').getByText('播放进度已重置').waitFor();
    await waitForProgress(page, ['当前第 1 步 / 2', '本步已返回 0/2 次', '累计 0 次请求']);
    await saveScreenshot(page, resetScreenshotPath);
    await sendViaPage(page, 'after-reset attempt=1', 503, temporaryFailure, 'temporarily-unavailable');
    await waitForProgress(page, ['当前第 1 步 / 2', '本步已返回 1/2 次', '累计 1 次请求']);

    await page.locator('#request-log-tab').click();
    await page.waitForFunction(() => {
      const latest = document.querySelector('#request-log-list .request-record');
      return latest?.textContent.includes('temporarily-unavailable') &&
        latest.textContent.includes('第 1 步 / 2');
    });
    const latestRequest = page.locator('#request-log-list .request-record').first();
    await latestRequest.locator('summary').click();
    const latestRequestText = await latestRequest.innerText();
    assert.match(latestRequestText, /原始响应[\s\S]*"variant_id": "temporarily-unavailable"/);
    assert.match(latestRequestText, /HTTP 503/);
    assert.match(latestRequestText, /顺序播放进度[\s\S]*第 1 步 \/ 2/);

    assert.deepEqual(pageErrors, [], `unexpected page errors: ${pageErrors.join('; ')}`);
    assert.deepEqual(consoleErrors, [], `unexpected console errors: ${consoleErrors.join('; ')}`);
    assert.equal(serverErrors.length, 3, `unexpected HTTP 5xx responses: ${JSON.stringify(serverErrors)}`);
    assert(serverErrors.every(error => error.status === 503 && new URL(error.url).pathname === requestPath));

    await saveScreenshot(page);
    console.log('浏览器端到端烟测通过：保存配置、查看 1/2 进度、重置为 0/2、两次 HTTP 503 后持续 HTTP 200，并验证重置后再次返回 HTTP 503。');
    console.log(`浏览器截图（已保存配置）：${configurationScreenshotPath}`);
    console.log(`浏览器截图（请求进度）：${progressScreenshotPath}`);
    console.log(`浏览器截图（重置后）：${resetScreenshotPath}`);
  } catch (error) {
    if (page && !page.isClosed()) {
      try {
        await saveScreenshot(page);
      } catch (screenshotError) {
        console.error(`Unable to capture browser failure screenshot: ${screenshotError.message}`);
      }
    }
    throw error;
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
