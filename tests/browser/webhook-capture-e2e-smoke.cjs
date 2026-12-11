const assert = require('node:assert/strict');
const { spawn, execFileSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { chromium } = require('playwright');

const root = path.resolve(__dirname, '../..');

function startMockServer(specPath) {
  const child = spawn(process.env.PYTHON || 'python3', [
    '-u', '-m', 'mockdock', '--文档', specPath,
    '--主机', '127.0.0.1', '--端口', '0'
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
    const timer = setTimeout(() => fail(new Error(`Mockdock 未能启动：${output}`)), 10000);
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
    child.once('exit', code => fail(new Error(`Mockdock 提前退出 (${code})：${output}`)));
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

function curl(args) {
  return execFileSync('curl', ['--silent', '--show-error', '--fail-with-body', ...args], {
    cwd: root,
    encoding: 'utf8'
  });
}

(async () => {
  const tempDir = fs.mkdtempSync(path.join(root, '.tmp-webhook-capture-browser-'));
  const specPath = path.join(tempDir, 'openapi.yaml');
  fs.copyFileSync(path.join(root, 'examples', 'openapi.yaml'), specPath);
  const { child, ready } = startMockServer(specPath);
  let browser;
  try {
    const baseUrl = await ready;
    browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
    const context = await browser.newContext();
    await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: baseUrl });
    const page = await context.newPage();
    await page.goto(`${baseUrl}/`, { waitUntil: 'domcontentloaded' });
    await page.locator('#webhook-capture-tab').click();
    await page.locator('#create-webhook-capture').click();

    const address = page.locator('#webhook-capture-address-panel .capture-address');
    await address.waitFor({ state: 'visible' });
    const callbackUrl = await address.textContent();
    const payload = { event: 'order.paid', order_id: '订单-42', amount: 18.5 };
    const response = curl([
      '--request', 'POST',
      callbackUrl + '?source=shop&attempt=2',
      '--header', 'Content-Type: application/json',
      '--header', 'X-Shop-Signature: signature-test',
      '--data-binary', JSON.stringify(payload),
      '--write-out', '\n%{http_code}'
    ]);
    assert.equal(response.split('\n').at(-1), '202', response);

    const request = page.locator('#webhook-capture-requests .capture-request').filter({ hasText: 'POST' });
    await request.waitFor({ state: 'visible', timeout: 5000 });
    await request.click();
    await page.locator('#webhook-capture-detail .capture-detail-section').nth(3).waitFor({ state: 'visible' });
    const details = await page.locator('#webhook-capture-detail .capture-detail-section').evaluateAll(sections =>
      Object.fromEntries(sections.map(section => [
        section.querySelector('h3').textContent,
        section.querySelector('pre').textContent
      ]))
    );
    assert(details['时间']);
    const headers = JSON.parse(details['请求头']);
    assert.equal(headers['Content-Type'], 'application/json');
    assert.equal(headers['X-Shop-Signature'], 'signature-test');
    assert.deepEqual(JSON.parse(details['查询参数']), { source: ['shop'], attempt: ['2'] });
    assert.deepEqual(JSON.parse(details['正文']), payload);

    await page.locator('#webhook-capture-detail').getByRole('button', { name: '复制请求内容' }).click();
    const copiedRequest = JSON.parse(await page.evaluate(() => navigator.clipboard.readText()));
    assert.equal(copiedRequest.method, 'POST');
    assert.deepEqual(copiedRequest.body, payload);

    await page.locator('#webhook-capture-detail').getByRole('button', { name: '生成路由草稿' }).click();
    const draftPre = page.locator('#webhook-capture-detail .capture-draft pre');
    await draftPre.waitFor({ state: 'visible' });
    const draft = JSON.parse(await draftPre.textContent());
    assert.equal(draft.method, 'POST');
    assert.equal(draft.path, '/webhook');
    assert.deepEqual(draft.query, { source: ['shop'], attempt: ['2'] });
    assert.deepEqual(draft.request_body, payload);

    await page.locator('#webhook-capture-detail .capture-draft').getByRole('button', { name: '复制草稿' }).click();
    const copiedDraft = JSON.parse(await page.evaluate(() => navigator.clipboard.readText()));
    assert.deepEqual(copiedDraft, draft);
    console.log('Webhook capture E2E smoke passed: curl POST, live page details, route draft, clipboard copy.');
  } finally {
    if (browser) await browser.close();
    await stopMockServer(child);
    fs.rmSync(tempDir, { recursive: true, force: true });
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
