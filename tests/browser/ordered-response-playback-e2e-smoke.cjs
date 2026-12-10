const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { spawn } = require('node:child_process');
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
    const fail = error => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      reject(error);
    };
    const timer = setTimeout(() => fail(new Error(`Mock 服务未启动：${output}`)), 10000);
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
    child.once('exit', code => fail(new Error(`Mock 服务退出（${code}）：${output}`)));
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
  throw new Error('Mock 服务尚未接受 HTTP 请求');
}

async function apiRequest(baseUrl, endpoint, method = 'GET', payload) {
  const response = await fetch(baseUrl + endpoint, {
    method,
    headers: payload === undefined ? {} : { 'Content-Type': 'application/json' },
    body: payload === undefined ? undefined : JSON.stringify(payload)
  });
  const result = await response.json();
  assert(response.ok, `${method} ${endpoint} failed with ${response.status}: ${JSON.stringify(result)}`);
  return result;
}

async function assertMockResponse(baseUrl, pathAndQuery, expected) {
  const response = await fetch(baseUrl + pathAndQuery);
  const body = await response.json();
  assert.equal(response.status, expected.status);
  assert.deepEqual(body, expected.body);
  assert.equal(response.headers.get('x-mockdock-scenario-id'), expected.id);
}

async function waitForProgress(page, parts) {
  await page.waitForFunction(expected => {
    const text = document.querySelector('#ordered-playback-progress')?.textContent || '';
    return expected.every(part => text.includes(part));
  }, parts);
}

(async () => {
  const smokeDirectory = fs.mkdtempSync(path.join(root, '.ordered-playback-smoke-'));
  const specPath = path.join(smokeDirectory, 'openapi.yaml');
  fs.writeFileSync(specPath, [
    'openapi: 3.0.3',
    'info:',
    '  title: 订单轮询浏览器烟测',
    "  version: '1.0.0'",
    'paths:',
    '  /api/orders/{orderId}:',
    '    get:',
    '      summary: 查询订单状态',
    '      responses:',
    "        '200':",
    '          description: 默认响应',
    '          content:',
    '            application/json:',
    '              example:',
    '                status: pending',
    ''
  ].join('\n'), 'utf8');

  const { child, ready } = startMockServer(specPath);
  let browser;
  try {
    const baseUrl = await ready;
    await waitForServer(baseUrl);
    const routeId = 'GET /api/orders/{orderId}';
    const processing = {
      id: 'polling-processing',
      name: '订单处理中',
      status: 202,
      headers: {},
      body: { orderId: 'order-1001', status: 'processing' },
      body_type: 'json'
    };
    const success = {
      id: 'polling-success',
      name: '订单已完成',
      status: 200,
      headers: {},
      body: { orderId: 'order-1001', status: 'succeeded' },
      body_type: 'json'
    };
    await apiRequest(baseUrl, '/_mockdock/response-variants', 'POST', {
      route_id: routeId,
      variant: processing
    });
    await apiRequest(baseUrl, '/_mockdock/response-variants', 'POST', {
      route_id: routeId,
      variant: success
    });

    browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
    const page = await browser.newPage();
    const pageErrors = [];
    page.on('pageerror', error => pageErrors.push(error.message));
    await page.goto(baseUrl, { waitUntil: 'domcontentloaded' });
    await page.locator('#routes button.route').filter({ hasText: '/api/orders/{orderId}' }).click();
    await page.locator('#ordered-response-playback').waitFor();
    await page.locator('#ordered-playback-add-step').click();
    await page.locator('#ordered-playback-variant-0').selectOption(processing.id);
    await page.locator('#ordered-playback-repeat-0').fill('2');
    await page.locator('#ordered-playback-add-step').click();
    await page.locator('#ordered-playback-variant-1').selectOption(success.id);
    await page.locator('#ordered-playback-repeat-1').fill('1');
    assert.match(await page.locator('#ordered-response-playback').innerText(), /按请求参数匹配规则/);
    await page.locator('#ordered-playback-save').click();
    await page.locator('#ordered-playback-status').getByText('顺序播放已保存').waitFor();
    await waitForProgress(page, ['当前第 1 步 / 2', '本步已返回 0/2 次']);

    const orderUrl = '/api/orders/order-1001';
    await assertMockResponse(baseUrl, orderUrl + '?poll=1', { status: 202, body: processing.body, id: processing.id });
    await assertMockResponse(baseUrl, orderUrl + '?poll=2', { status: 202, body: processing.body, id: processing.id });
    await assertMockResponse(baseUrl, orderUrl + '?poll=3', { status: 200, body: success.body, id: success.id });
    await assertMockResponse(baseUrl, orderUrl + '?poll=4', { status: 200, body: success.body, id: success.id });
    await waitForProgress(page, [
      '当前第 2 步 / 2', '本步已返回 1/1 次', '已保持最后一步', '累计 4 次请求'
    ]);

    await page.locator('#ordered-playback-mode').selectOption('loop');
    await page.locator('#ordered-playback-save').click();
    await page.locator('#ordered-playback-status').getByText('顺序播放已保存').waitFor();
    await waitForProgress(page, ['当前第 1 步 / 2', '本步已返回 0/2 次', '循环播放']);
    await assertMockResponse(baseUrl, orderUrl, { status: 202, body: processing.body, id: processing.id });
    await assertMockResponse(baseUrl, orderUrl, { status: 202, body: processing.body, id: processing.id });
    await assertMockResponse(baseUrl, orderUrl, { status: 200, body: success.body, id: success.id });
    await assertMockResponse(baseUrl, orderUrl, { status: 202, body: processing.body, id: processing.id });
    await waitForProgress(page, ['当前第 1 步 / 2', '本步已返回 1/2 次', '循环播放', '累计 4 次请求']);

    await assertMockResponse(baseUrl, orderUrl, { status: 202, body: processing.body, id: processing.id });
    await waitForProgress(page, ['当前第 1 步 / 2', '本步已返回 2/2 次', '累计 5 次请求']);
    await page.locator('#ordered-playback-reset').click();
    await page.locator('#ordered-playback-status').getByText('播放进度已重置').waitFor();
    await waitForProgress(page, ['当前第 1 步 / 2', '本步已返回 0/2 次', '累计 0 次请求']);
    await assertMockResponse(baseUrl, orderUrl, { status: 202, body: processing.body, id: processing.id });
    await waitForProgress(page, ['当前第 1 步 / 2', '本步已返回 1/2 次', '累计 1 次请求']);
    assert.deepEqual(pageErrors, []);
    console.log('顺序播放浏览器烟测通过：网页配置后，真实 HTTP 请求验证保持末步、循环与网页重置进度。');
  } finally {
    if (browser) await browser.close();
    await stopMockServer(child);
    fs.rmSync(smokeDirectory, { recursive: true, force: true });
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
