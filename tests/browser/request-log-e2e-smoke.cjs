const assert = require('node:assert/strict');
const { spawn, execFileSync } = require('node:child_process');
const path = require('node:path');
const { chromium } = require('playwright');

const root = path.resolve(__dirname, '../..');

function startMockServer() {
  const child = spawn(process.env.PYTHON || 'python3', [
    '-u', '-m', 'mockdock', '--spec', 'examples/openapi.yaml',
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
  if (!child || child.exitCode !== null) return;
  child.kill('SIGTERM');
  await Promise.race([
    new Promise(resolve => child.once('exit', resolve)),
    new Promise(resolve => setTimeout(resolve, 2000))
  ]);
  if (child.exitCode === null) child.kill('SIGKILL');
}

async function waitForServer(baseUrl) {
  for (let attempt = 0; attempt < 50; attempt += 1) {
    try {
      const response = await fetch(`${baseUrl}/`);
      if (response.ok) return;
    } catch {}
    await new Promise(resolve => setTimeout(resolve, 100));
  }
  throw new Error('Mock server did not accept HTTP requests');
}

function curl(args) {
  return execFileSync('curl', ['--fail', '--silent', '--show-error', ...args], {
    cwd: root,
    encoding: 'utf8'
  });
}

(async () => {
  const { child, ready } = startMockServer();
  let browser;
  try {
    const baseUrl = await ready;
    await waitForServer(baseUrl);

    const getResponse = JSON.parse(curl([
      '--get', `${baseUrl}/api/books`,
      '--data-urlencode', 'q=自动化冒烟', '--data-urlencode', 'page=7',
      '--header', 'X-Smoke-Case: get-synthetic'
    ]));
    assert.equal(getResponse[0].title, '百年孤独');
    const expectedBody = { title: '端到端冒烟', author: '自动化测试' };
    const postResponse = JSON.parse(curl([
      `${baseUrl}/api/books`, '--header', 'Content-Type: application/json',
      '--header', 'X-Smoke-Case: post-synthetic', '--data-raw', JSON.stringify(expectedBody)
    ]));
    assert.equal(postResponse.id, 'book-003');

    browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
    const context = await browser.newContext();
    await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: baseUrl });
    const page = await context.newPage();
    await page.goto(`${baseUrl}/`, { waitUntil: 'domcontentloaded' });
    await page.locator('#request-log-tab').click();
    await page.waitForFunction(() => document.querySelectorAll('#request-log-list .request-record').length === 2);

    const records = page.locator('#request-log-list .request-record');
    await records.nth(0).locator('summary').click();
    await records.nth(1).locator('summary').click();
    const rows = await records.evaluateAll(nodes => nodes.map(record => ({
      method: record.querySelector('.method').textContent,
      path: record.querySelector('.request-record-path').textContent,
      details: Object.fromEntries([...record.querySelectorAll('.request-log-detail')].map(section => [
        section.querySelector('h3').textContent,
        section.querySelector('pre').textContent
      ]))
    })));
    const header = (headers, name) => Object.entries(headers).find(([key]) => key.toLowerCase() === name.toLowerCase())?.[1];
    const get = rows.find(row => row.method === 'GET');
    const post = rows.find(row => row.method === 'POST');
    assert(get && post, 'both request methods are shown');
    assert.equal(get.path, '/api/books');
    assert.deepEqual(JSON.parse(get.details['查询参数']), { q: ['自动化冒烟'], page: ['7'] });
    assert.equal(header(JSON.parse(get.details['请求头']), 'X-Smoke-Case'), 'get-synthetic');
    assert.equal(get.details['请求体'], '（空）');
    assert.equal(post.path, '/api/books');
    assert.deepEqual(JSON.parse(post.details['查询参数']), {});
    assert.equal(header(JSON.parse(post.details['请求头']), 'X-Smoke-Case'), 'post-synthetic');
    assert.deepEqual(JSON.parse(post.details['请求体']), expectedBody);

    const getRecord = records.filter({ has: page.locator('.method', { hasText: 'GET' }) });
    const copyButton = getRecord.locator('.request-log-copy');
    await page.evaluate(() => navigator.clipboard.writeText(''));
    await copyButton.click();
    await page.waitForFunction(async () => (await navigator.clipboard.readText()).includes('"method": "GET"'));
    const copied = JSON.parse(await page.evaluate(() => navigator.clipboard.readText()));
    assert.equal(copied.method, 'GET');
    assert.equal(copied.path, '/api/books');
    assert.deepEqual(copied.query, { q: ['自动化冒烟'], page: ['7'] });
    assert.equal(header(copied.headers, 'X-Smoke-Case'), 'get-synthetic');
    assert.equal(copied.body, null);

    await page.locator('#clear-request-log').click();
    await page.locator('#request-log-list').getByText('还没有收到请求').waitFor();
    assert.deepEqual(await page.evaluate(async () => (await fetch('/_mockdock/request-log')).json()), { requests: [] });
    console.log('Request-log E2E smoke passed: curl GET/POST, UI details, clipboard copy, clear.');
  } finally {
    if (browser) await browser.close();
    await stopMockServer(child);
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
