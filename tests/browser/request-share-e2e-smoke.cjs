const assert = require('node:assert/strict');
const fs = require('node:fs');
const { execFileSync, spawn } = require('node:child_process');
const path = require('node:path');
const { chromium } = require('playwright');

const root = path.resolve(__dirname, '../..');

function startMockServer(specPath) {
  const child = spawn(process.env.PYTHON || 'python3', [
    '-u', '-m', 'mockdock', '--spec', specPath,
    '--host', '127.0.0.1', '--port', '0'
  ], { cwd: root, stdio: ['ignore', 'pipe', 'inherit'] });
  const ready = new Promise((resolve, reject) => {
    let output = '';
    let settled = false;
    const timer = setTimeout(() => fail(new Error(`Mock server did not start: ${output}`)), 10000);
    const fail = error => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      reject(error);
    };
    child.stdout.setEncoding('utf8');
    child.stdout.on('data', chunk => {
      output += chunk;
      const match = output.match(/Mockdock 已启动：http:\/\/127\.0\.0\.1:(\d+)\//);
      if (!match || settled) return;
      settled = true;
      clearTimeout(timer);
      resolve(`http://127.0.0.1:${match[1]}`);
    });
    child.once('error', fail);
    child.once('exit', code => fail(new Error(`Mock server exited (${code}): ${output}`)));
  });
  return { child, ready };
}

async function stopMockServer(child) {
  if (!child || child.exitCode !== null || child.signalCode !== null) return;
  child.kill('SIGTERM');
  const stopped = () => new Promise(resolve => {
    if (child.exitCode !== null || child.signalCode !== null) return resolve();
    child.once('exit', resolve);
  });
  await Promise.race([stopped(), new Promise(resolve => setTimeout(resolve, 2000))]);
  if (child.exitCode === null) {
    child.kill('SIGKILL');
    await stopped();
  }
}

async function waitForServer(baseUrl) {
  for (let attempt = 0; attempt < 50; attempt += 1) {
    try {
      if ((await fetch(`${baseUrl}/`)).ok) return;
    } catch {}
    await new Promise(resolve => setTimeout(resolve, 100));
  }
  throw new Error('Mock server did not accept HTTP requests');
}

async function readApi(page, endpoint, options) {
  return page.evaluate(async ({ endpoint, options }) => {
    const response = await fetch(endpoint, options);
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
    return result;
  }, { endpoint, options });
}

(async () => {
  const smokeDirectory = fs.mkdtempSync(path.join(root, '.request-share-smoke-'));
  const specPath = path.join(smokeDirectory, 'openapi.yaml');
  fs.writeFileSync(specPath, [
    'openapi: 3.0.3',
    'info:',
    '  title: 分享页面浏览器烟测',
    "  version: '1.0.0'",
    'paths:',
    '  /api/seed:',
    '    get:',
    '      summary: 烟测初始路由',
    '      responses:',
    "        '200':",
    '          description: 成功',
    ''
  ].join('\n'), 'utf8');
  const { child, ready } = startMockServer(specPath);
  let browser;
  try {
    const baseUrl = await ready;
    await waitForServer(baseUrl);

    browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
    const context = await browser.newContext();
    await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: baseUrl });
    const page = await context.newPage();
    await page.goto(baseUrl, { waitUntil: 'domcontentloaded' });

    const routePath = '/api/share-smoke';
    const seedBody = { seed: 'route-example' };
    await page.locator('#curl-import-tab').click();
    await page.locator('#curl-command').fill(
      `curl 'https://example.test${routePath}?q=initial' -H 'Content-Type: application/json' --data-raw '${JSON.stringify(seedBody)}'`
    );
    await page.locator('#curl-preview-button').click();
    await page.locator('#curl-create-button').waitFor({ state: 'visible' });
    await page.locator('#curl-create-button').click();
    const importedRoute = page.locator('#routes button.route').filter({ hasText: routePath });
    await importedRoute.waitFor({ state: 'visible' });
    await importedRoute.click();
    await page.locator('#detail').getByText(/分享试调用/).waitFor();

    const routeId = `POST ${routePath}`;
    const variantId = 'share-smoke-response';
    const responseBody = { ok: true, source: 'share-page-smoke' };
    const variants = await readApi(page, '/_mockdock/response-variants');
    assert(variants.routes.some(route => route.id === routeId), 'created route is registered in the real mock server');
    await readApi(page, '/_mockdock/response-variants', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        route_id: routeId,
        variant: {
          id: variantId,
          name: '分享页烟测响应',
          status: 201,
          headers: { 'X-Share-Smoke-Response': 'verified' },
          body: responseBody,
          body_type: 'json'
        }
      })
    });
    await readApi(page, '/_mockdock/response-variants/selected', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ route_id: routeId, variant_id: variantId })
    });

    const shareEntry = page.locator('#detail a, #detail button').filter({ hasText: /分享试调用/ }).first();
    const sharePopupPromise = page.waitForEvent('popup');
    await shareEntry.click();
    const sharePage = await sharePopupPromise;
    await sharePage.waitForURL(url => url.pathname === '/_mockdock/share');
    await sharePage.locator('#share-query').waitFor();
    assert.equal(new URL(sharePage.url()).searchParams.get('method'), 'POST');
    assert.equal(new URL(sharePage.url()).searchParams.get('path'), routePath);
    assert((await sharePage.locator('#share-query').inputValue()).includes('initial'), 'share page pre-fills the imported request example');
    assert.match(await sharePage.locator('#share-headers').inputValue(), /Content-Type:\s*application\/json/i);
    assert((await sharePage.locator('#share-body').inputValue()).includes('route-example'));

    const query = { q: '分享页联调', repeated: ['a', 'b'] };
    const authorizationSentinel = 'share-smoke-secret-sentinel';
    const headers = {
      'Content-Type': 'application/json',
      'X-Share-Smoke': 'sent-from-browser',
      Authorization: 'Bearer ' + authorizationSentinel
    };
    const requestBody = { title: '真实浏览器调用', count: 3 };
    await sharePage.locator('#share-query').fill('q=' + query.q + '\nrepeated=a\nrepeated=b');
    await sharePage.locator('#share-headers').fill(
      'Content-Type: application/json\nX-Share-Smoke: ' + headers['X-Share-Smoke'] +
      '\nAuthorization: ' + headers.Authorization
    );
    await sharePage.locator('#share-body').fill(JSON.stringify(requestBody, null, 2));
    await sharePage.locator('#share-send').click();
    await sharePage.waitForFunction(() => /\b201\b/.test(document.querySelector('#share-status')?.textContent || ''));

    const shownHeaders = await sharePage.locator('#share-response-headers').evaluate(el => 'value' in el ? el.value : el.textContent);
    const shownBody = await sharePage.locator('#share-response-body').evaluate(el => 'value' in el ? el.value : el.textContent);
    assert.match(shownHeaders, /X-Share-Smoke-Response/i);
    assert.deepEqual(JSON.parse(shownBody), responseBody);
    const curlText = await sharePage.locator('#share-curl').evaluate(el => 'value' in el ? el.value : el.textContent);
    assert.match(curlText, /curl/i);
    assert.match(curlText, /\/api\/share-smoke/);
    assert.match(curlText, /sent-from-browser/);
    assert.match(curlText, /真实浏览器调用/);
    await sharePage.locator('#share-copy-curl').click();
    await sharePage.waitForFunction(async () => (await navigator.clipboard.readText()).startsWith('curl '));
    const copiedCurlText = await sharePage.evaluate(() => navigator.clipboard.readText());
    assert.equal(copiedCurlText, curlText);
    const curlOutput = execFileSync('sh', ['-c', copiedCurlText], { encoding: 'utf8', timeout: 10000 });
    assert.deepEqual(JSON.parse(curlOutput), responseBody, 'the copied curl command replays the share-page request');

    const log = await readApi(page, '/_mockdock/request-log');
    const shareRequests = log.requests
      .filter(item => item.method === 'POST' && item.path === routePath)
      .sort((left, right) => left.id - right.id);
    assert.equal(shareRequests.length, 2, 'the share-page call and copied curl replay are both logged');
    const [record, curlRecord] = shareRequests;
    assert.deepEqual(record.query, { q: [query.q], repeated: query.repeated });
    assert.equal(Object.entries(record.headers).find(([name]) => name.toLowerCase() === 'x-share-smoke')?.[1], headers['X-Share-Smoke']);
    assert(!JSON.stringify(record).includes(authorizationSentinel), 'the request log does not expose authorization secrets');
    assert.deepEqual(record.body, requestBody);
    assert.equal(curlRecord.status, 201, 'the copied curl replay receives the configured response status');
    assert.deepEqual(curlRecord.query, { q: [query.q], repeated: query.repeated });
    assert.equal(Object.entries(curlRecord.headers).find(([name]) => name.toLowerCase() === 'x-share-smoke')?.[1], headers['X-Share-Smoke']);
    assert(!JSON.stringify(curlRecord).includes(authorizationSentinel), 'the curl replay log does not expose authorization secrets');
    assert.deepEqual(curlRecord.body, requestBody);
    console.log('Request-share E2E smoke passed: copy and replay curl, verify response and request log.');
  } finally {
    if (browser) await browser.close();
    await stopMockServer(child);
    fs.rmSync(smokeDirectory, { recursive: true, force: true });
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
