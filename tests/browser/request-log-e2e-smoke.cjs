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

function curlStatus(args) {
  return execFileSync('curl', ['--silent', '--show-error', '--output', '/dev/null', '--write-out', '%{http_code}', ...args], {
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
      '--data-urlencode', 'apiKey=query-secret-synthetic',
      '--header', 'X-Smoke-Case: get-synthetic',
      '--header', 'Authorization: Bearer synthetic-secret'
    ]));
    assert.equal(getResponse[0].title, '百年孤独');
    const expectedBody = { title: '端到端冒烟', author: '自动化测试', password: 'body-secret-synthetic' };
    const expectedLoggedBody = { title: '端到端冒烟', author: '自动化测试', password: '[已脱敏]' };
    const expectedSafeBody = { title: '端到端冒烟', author: '自动化测试' };
    const postResponse = JSON.parse(curl([
      `${baseUrl}/api/books`, '--header', 'Content-Type: application/json',
      '--header', 'X-Smoke-Case: post-synthetic', '--data-raw', JSON.stringify(expectedBody)
    ]));
    assert.equal(postResponse.id, 'book-003');
    const detailResponse = JSON.parse(curl([
      '--get', `${baseUrl}/api/books/book-001`,
      '--data-urlencode', 'includeReviews=true'
    ]));
    assert.equal(detailResponse.id, 'book-001');
    assert.equal(curlStatus(['--request', 'PUT', `${baseUrl}/api/books`]), '405');
    assert.equal(curlStatus([`${baseUrl}/not-a-mock-route`]), '404');

    const rawLog = await (await fetch(`${baseUrl}/_mockdock/request-log`)).json();
    assert.equal(rawLog.requests.length, 4, 'only requests resolved against mock routes are recorded');
    assert.deepEqual(
      rawLog.requests.map(({ method, path }) => `${method} ${path}`).sort(),
      ['GET /api/books', 'GET /api/books/book-001', 'POST /api/books', 'PUT /api/books']
    );
    assert(!JSON.stringify(rawLog).includes('/not-a-mock-route'), 'unmatched paths are not recorded');
    assert(!JSON.stringify(rawLog).includes('synthetic-secret'), 'authentication values are absent from the raw log API');
    const rawGet = rawLog.requests.find(request => request.method === 'GET' && request.path === '/api/books');
    assert.equal(Object.entries(rawGet.headers).find(([name]) => name.toLowerCase() === 'authorization')?.[1], '[已脱敏]');

    browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
    const context = await browser.newContext();
    await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: baseUrl });
    const page = await context.newPage();
    await page.goto(`${baseUrl}/`, { waitUntil: 'domcontentloaded' });
    await page.locator('#request-log-tab').click();
    await page.waitForFunction(() => document.querySelectorAll('#request-log-list .request-record').length === 4);
    await page.waitForTimeout(1700);
    assert.equal(await page.locator('#request-log-list .request-record').count(), 4,
      'management-page polling does not create mock request records');

    const records = page.locator('#request-log-list .request-record');
    await records.evaluateAll(nodes => nodes.forEach(record => { record.open = true; }));
    const rows = await records.evaluateAll(nodes => nodes.map(record => ({
      method: record.querySelector('.method').textContent,
      path: record.querySelector('.request-record-path').textContent,
      time: record.querySelector('.request-record-time')?.textContent,
      status: record.querySelector('.request-record-response-status')?.textContent,
      details: Object.fromEntries([...record.querySelectorAll('.request-log-detail')].map(section => [
        section.querySelector('h3').textContent,
        section.querySelector('pre').textContent
      ]))
    })));
    const header = (headers, name) => Object.entries(headers).find(([key]) => key.toLowerCase() === name.toLowerCase())?.[1];
    const get = rows.find(row => row.method === 'GET' && row.path === '/api/books');
    const post = rows.find(row => row.method === 'POST');
    assert(get && post, 'both request methods are shown');
    assert(get.time, 'request timestamp is shown');
    assert.equal(get.path, '/api/books');
    assert.deepEqual(JSON.parse(get.details['查询参数']), { q: ['自动化冒烟'], page: ['7'], apiKey: ['[已脱敏]'] });
    assert.equal(header(JSON.parse(get.details['请求头']), 'X-Smoke-Case'), 'get-synthetic');
    assert.equal(header(JSON.parse(get.details['请求头']), 'Authorization'), '[已脱敏]');
    assert(!JSON.stringify(get.details).includes('synthetic-secret'), 'authentication values are hidden');
    assert.equal(get.details['请求体'], '（空）');
    assert.match(get.status, /200/);
    assert.equal(post.path, '/api/books');
    assert.deepEqual(JSON.parse(post.details['查询参数']), {});
    assert.equal(header(JSON.parse(post.details['请求头']), 'X-Smoke-Case'), 'post-synthetic');
    assert.deepEqual(JSON.parse(post.details['请求体']), expectedLoggedBody);
    assert.match(post.status, /201/);

    const statusFilter = page.locator('#request-log-status-filter');
    await statusFilter.selectOption('status:405');
    await page.waitForFunction(() => document.querySelectorAll('#request-log-list .request-record').length === 1);
    assert.equal(await page.locator('#request-log-list .request-record .method').textContent(), 'PUT');
    await statusFilter.selectOption('status:201');
    await page.waitForFunction(() => document.querySelectorAll('#request-log-list .request-record').length === 1);
    assert.equal(await page.locator('#request-log-list .request-record .method').textContent(), 'POST');
    await statusFilter.selectOption('status:200');
    await page.waitForFunction(() => document.querySelectorAll('#request-log-list .request-record').length === 2);

    const detailRoute = page.locator('#request-log-routes .request-log-route').filter({ hasText: '/api/books/{bookId}' });
    await detailRoute.click();
    await page.waitForFunction(() => document.querySelectorAll('#request-log-list .request-record').length === 1);
    assert((await page.locator('#request-log-list .request-record .request-record-path').textContent()).includes('/api/books/book-001'));
    await page.locator('#request-log-routes .request-log-route').first().click();
    await statusFilter.selectOption('all');
    await page.waitForFunction(() => document.querySelectorAll('#request-log-list .request-record').length === 4);

    await page.locator('#routes-tab').click();
    const booksRoute = page.locator('#routes .route')
      .filter({ has: page.locator('.method', { hasText: /^GET$/ }) })
      .filter({ has: page.locator('.route-path', { hasText: /^\/api\/books$/ }) });
    await booksRoute.click();
    const routeHistory = page.locator('#route-request-history-list .route-request-record');
    await page.waitForFunction(() => document.querySelectorAll('#route-request-history-list .route-request-record').length === 3);
    const historyGet = routeHistory
      .filter({ has: page.locator('.method', { hasText: /^GET$/ }) })
      .filter({ has: page.locator('.request-record-path', { hasText: /^\/api\/books$/ }) });
    await historyGet.locator('summary').click();
    const historyDetails = Object.fromEntries(await historyGet.locator('.request-log-detail').evaluateAll(sections =>
      sections.map(section => [section.querySelector('h3').textContent, section.querySelector('pre').textContent])
    ));
    assert.deepEqual(JSON.parse(historyDetails['查询参数']), { q: ['自动化冒烟'], page: ['7'] });
    assert.equal(historyDetails['响应状态'], 'HTTP 200');
    await page.evaluate(() => navigator.clipboard.writeText(''));
    await historyGet.locator('.request-log-curl-copy').click();
    await page.waitForFunction(async () => (await navigator.clipboard.readText()).startsWith('curl -X'));
    const copiedCurl = await page.evaluate(() => navigator.clipboard.readText());
    assert(copiedCurl.includes(`'${baseUrl}/api/books?q=%E8%87%AA%E5%8A%A8%E5%8C%96%E5%86%92%E7%83%9F&page=7'`));
    assert(!copiedCurl.includes('apiKey'), 'copied cURL omits redacted query fields');
    assert(copiedCurl.includes("-H 'X-Smoke-Case: get-synthetic'"));
    assert(!copiedCurl.includes('Authorization:'), 'copied cURL omits redacted authorization headers');
    assert(!copiedCurl.includes('synthetic-secret'), 'copied cURL keeps sensitive headers redacted');
    assert(!copiedCurl.includes('[已脱敏]'));
    const routeStatusFilter = page.locator('#route-request-history-status-filter');
    await routeStatusFilter.selectOption('status:405');
    await page.waitForFunction(() => document.querySelectorAll('#route-request-history-list .route-request-record').length === 1);
    assert.equal(await routeHistory.locator('.method').textContent(), 'PUT');
    assert.equal(await routeHistory.locator('.request-log-replay').isDisabled(), true);
    await routeStatusFilter.selectOption('status:201');
    await page.waitForFunction(() => document.querySelectorAll('#route-request-history-list .route-request-record').length === 1);
    assert.equal(await routeHistory.locator('.method').textContent(), 'POST');
    await routeStatusFilter.selectOption('all');
    await page.waitForFunction(() => document.querySelectorAll('#route-request-history-list .route-request-record').length === 3);

    const historyPost = routeHistory.filter({ has: page.locator('.method', { hasText: /^POST$/ }) });
    await historyPost.locator('summary').click();
    await page.evaluate(() => navigator.clipboard.writeText(''));
    await historyPost.locator('.request-log-curl-copy').click();
    await page.waitForFunction(async () => (await navigator.clipboard.readText()).startsWith('curl -X'));
    const copiedPostCurl = await page.evaluate(() => navigator.clipboard.readText());
    assert(copiedPostCurl.includes(`'${baseUrl}/api/books'`));
    assert(copiedPostCurl.includes("-H 'Content-Type: application/json'"));
    assert(copiedPostCurl.includes(`--data-raw '${JSON.stringify(expectedSafeBody)}'`));
    assert(!copiedPostCurl.includes('body-secret-synthetic'), 'copied cURL omits redacted body fields');
    await historyPost.locator('.request-log-replay').click();
    await page.locator('#detail > .subtitle').filter({ hasText: /^POST \/api\/books/ }).waitFor();

    await page.locator('#request-log-tab').click();
    const getRecord = records
      .filter({ has: page.locator('.method', { hasText: /^GET$/ }) })
      .filter({ has: page.locator('.request-record-path', { hasText: /^\/api\/books$/ }) });
    await getRecord.locator('summary').click();
    const copyButton = getRecord.locator('.request-log-copy');
    await page.evaluate(() => navigator.clipboard.writeText(''));
    await copyButton.click();
    await page.waitForFunction(async () => (await navigator.clipboard.readText()).includes('"method": "GET"'));
    const copied = JSON.parse(await page.evaluate(() => navigator.clipboard.readText()));
    assert.equal(copied.method, 'GET');
    assert.equal(copied.path, '/api/books');
    assert.deepEqual(copied.query, { q: ['自动化冒烟'], page: ['7'], apiKey: ['[已脱敏]'] });
    assert.equal(header(copied.headers, 'X-Smoke-Case'), 'get-synthetic');
    assert.equal(header(copied.headers, 'Authorization'), '[已脱敏]');
    assert.equal(copied.body, null);

    await page.evaluate(() => navigator.clipboard.writeText(''));
    await getRecord.locator('.request-log-curl-copy').click();
    await page.waitForFunction(async () => (await navigator.clipboard.readText()).startsWith('curl -X'));
    const copiedMainGetCurl = await page.evaluate(() => navigator.clipboard.readText());
    assert(copiedMainGetCurl.includes(`'${baseUrl}/api/books?q=%E8%87%AA%E5%8A%A8%E5%8C%96%E5%86%92%E7%83%9F&page=7'`));
    assert(!copiedMainGetCurl.includes('apiKey'));
    assert(copiedMainGetCurl.includes("-H 'X-Smoke-Case: get-synthetic'"));
    assert(!copiedMainGetCurl.includes('Authorization:'));
    assert(!copiedMainGetCurl.includes('[已脱敏]'));
    assert(!copiedMainGetCurl.includes('synthetic-secret'));

    const postRecord = records.filter({ has: page.locator('.method', { hasText: 'POST' }) });
    await postRecord.locator('summary').click();
    await page.evaluate(() => navigator.clipboard.writeText(''));
    await postRecord.locator('.request-log-curl-copy').click();
    await page.waitForFunction(async () => (await navigator.clipboard.readText()).startsWith('curl -X'));
    const copiedMainPostCurl = await page.evaluate(() => navigator.clipboard.readText());
    assert(copiedMainPostCurl.includes(`'${baseUrl}/api/books'`));
    assert(copiedMainPostCurl.includes("-H 'Content-Type: application/json'"));
    assert(copiedMainPostCurl.includes(`--data-raw '${JSON.stringify(expectedSafeBody)}'`));
    assert(!copiedMainPostCurl.includes('body-secret-synthetic'));
    await postRecord.locator('.request-log-replay').click();
    const targetUrl = page.locator('#request-target-url');
    await targetUrl.waitFor();
    assert((await targetUrl.inputValue()).startsWith(baseUrl + '/api/books'));
    await page.locator('#request-extra-query').fill(JSON.stringify({ replayCase: 'edited' }));
    await page.locator('#request-extra-headers').fill(JSON.stringify({ 'X-Smoke-Case': 'replay-edited' }));
    const replayBody = { title: '修改后图书', author: '浏览器重放冒烟' };
    await page.locator('#request-body-input').fill(JSON.stringify(replayBody));
    await page.locator('#request-send-button').click();
    await page.waitForFunction(() => document.querySelector('#response-status')?.textContent.includes('201'));

    await page.locator('#request-log-tab').click();
    await page.waitForFunction(() => document.querySelectorAll('#request-log-list .request-record').length === 5);
    const replayRecord = page.locator('#request-log-list .request-record').filter({
      has: page.locator('.request-record-path', { hasText: '/api/books' })
    }).filter({ has: page.locator('.method', { hasText: 'POST' }) }).first();
    await replayRecord.locator('summary').click();
    const replayDetails = Object.fromEntries(await replayRecord.locator('.request-log-detail').evaluateAll(sections =>
      sections.map(section => [section.querySelector('h3').textContent, section.querySelector('pre').textContent])
    ));
    assert.deepEqual(JSON.parse(replayDetails['查询参数']), { replayCase: ['edited'] });
    assert.equal(header(JSON.parse(replayDetails['请求头']), 'X-Smoke-Case'), 'replay-edited');
    assert.deepEqual(JSON.parse(replayDetails['请求体']), replayBody);

    await page.locator('#request-log-status-filter').selectOption('all');
    await page.locator('#clear-request-log').click();
    await page.locator('#request-log-list').getByText('还没有收到请求').waitFor();
    assert.deepEqual(await page.evaluate(async () => (await fetch('/_mockdock/request-log')).json()), { requests: [] });
    console.log('Request-log E2E smoke passed: curl requests, UI filters/redaction, replay, clipboard copy, and clear.');
  } finally {
    if (browser) await browser.close();
    await stopMockServer(child);
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
