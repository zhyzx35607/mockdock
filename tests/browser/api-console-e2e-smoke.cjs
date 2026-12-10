const assert = require('node:assert/strict');
const fs = require('node:fs');
const { spawn } = require('node:child_process');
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

async function readApi(page, endpoint) {
  return page.evaluate(async endpoint => {
    const response = await fetch(endpoint);
    if (!response.ok) throw new Error(`HTTP ${response.status} for ${endpoint}`);
    return response.json();
  }, endpoint);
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

(async () => {
  const smokeDirectory = fs.mkdtempSync(path.join(root, '.api-console-smoke-'));
  const specPath = path.join(smokeDirectory, 'openapi.yaml');
  fs.writeFileSync(specPath, [
    'openapi: 3.0.3',
    'info:',
    '  title: 接口目录端到端烟测',
    "  version: '1.0.0'",
    'paths:',
    '  /api/console-items:',
    '    get:',
    '      summary: 查询目录条目',
    '      parameters:',
    '        - name: keyword',
    '          in: query',
    '          schema:',
    '            type: string',
    '          example: 目录示例关键词',
    '      responses:',
    "        '200':",
    '          description: 目录查询结果',
    '          content:',
    '            application/json:',
    '              example:',
    '                items:',
    '                  - id: 17',
    '                    name: 目录查询响应',
    '    post:',
    '      summary: 创建目录条目',
    '      requestBody:',
    '        required: true',
    '        content:',
    '          application/json:',
    '            example:',
    '              name: 目录创建示例',
    '      responses:',
    "        '201':",
    '          description: 新建的目录条目',
    '          content:',
    '            application/json:',
    '              example:',
    '                id: 18',
    '                name: 目录创建响应',
    ''
  ].join('\n'), 'utf8');

  const { child, ready } = startMockServer(specPath);
  let browser;
  try {
    const baseUrl = await ready;
    await waitForServer(baseUrl);

    browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
    const page = await browser.newPage();
    await page.goto(`${baseUrl}/docs`, { waitUntil: 'domcontentloaded' });

    const getCard = page.locator('#api-console-routes [data-route-id="GET /api/console-items"]');
    const postCard = page.locator('#api-console-routes [data-route-id="POST /api/console-items"]');
    await getCard.waitFor({ state: 'visible' });
    await postCard.waitFor({ state: 'visible' });
    assert.match(await getCard.innerText(), /目录查询响应/);
    assert.match(await postCard.innerText(), /目录创建响应/);

    const getIndex = (await getCard.locator('[id^="api-console-send-"]').getAttribute('id'))
      .slice('api-console-send-'.length);
    const postIndex = (await postCard.locator('[id^="api-console-send-"]').getAttribute('id'))
      .slice('api-console-send-'.length);
    const getQuery = getCard.getByLabel(/查询参数/);
    assert.equal(await getQuery.inputValue(), 'keyword=目录示例关键词');
    await getQuery.fill('keyword=真实接口目录烟测');
    await getCard.locator(`#api-console-send-${getIndex}`).click();
    await page.locator(`#api-console-response-status-${getIndex}`).getByText(/200/).waitFor();
    const getResponse = await page.locator(`#api-console-response-body-${getIndex}`).innerText();
    assert.deepEqual(JSON.parse(getResponse), { items: [{ id: 17, name: '目录查询响应' }] });

    const submittedBody = { name: '通过接口目录发送的真实 POST' };
    const postBody = postCard.getByLabel(/请求体/);
    assert.deepEqual(JSON.parse(await postBody.inputValue()), { name: '目录创建示例' });
    await postBody.fill(JSON.stringify(submittedBody, null, 2));
    await postCard.locator(`#api-console-send-${postIndex}`).click();
    await page.locator(`#api-console-response-status-${postIndex}`).getByText(/201/).waitFor();
    const postResponse = await page.locator(`#api-console-response-body-${postIndex}`).innerText();
    assert.deepEqual(JSON.parse(postResponse), { id: 18, name: '目录创建响应' });

    const log = await readApi(page, '/_mockdock/request-log');
    const getRecord = log.requests.find(item => item.method === 'GET' && item.path === '/api/console-items');
    const postRecord = log.requests.find(item => item.method === 'POST' && item.path === '/api/console-items');
    assert(getRecord, 'the real GET request was recorded by Mockdock');
    assert.deepEqual(getRecord.query, { keyword: ['真实接口目录烟测'] });
    assert(postRecord, 'the real POST request was recorded by Mockdock');
    assert.deepEqual(postRecord.body, submittedBody);

    await getCard.locator(`#api-console-logs-toggle-${getIndex}`).click();
    const getLogs = page.locator(`#api-console-logs-${getIndex}`);
    const getLogRecord = getLogs.locator('.log-record');
    await getLogRecord.waitFor({ state: 'visible' });
    await getLogRecord.locator('summary').click();
    assert.match(await getLogRecord.innerText(), /真实接口目录烟测/);
    await postCard.locator(`#api-console-logs-toggle-${postIndex}`).click();
    const postLogs = page.locator(`#api-console-logs-${postIndex}`);
    const postLogRecord = postLogs.locator('.log-record');
    await postLogRecord.waitFor({ state: 'visible' });
    await postLogRecord.locator('summary').click();
    assert.match(await postLogRecord.innerText(), /通过接口目录发送的真实 POST/);

    console.log('API-console E2E smoke passed: real GET/POST requests, responses, and route-filtered logs.');
  } finally {
    if (browser) await browser.close();
    await stopMockServer(child);
    fs.rmSync(smokeDirectory, { recursive: true, force: true });
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
