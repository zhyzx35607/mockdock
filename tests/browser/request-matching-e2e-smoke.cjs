const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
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
    const timer = setTimeout(() => fail(new Error(`模拟服务未启动：${output}`)), 10000);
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
    child.once('exit', code => fail(new Error(`模拟服务退出（${code}）：${output}`)));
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

async function apiRequest(baseUrl, endpoint, method = 'GET', payload) {
  const response = await fetch(baseUrl + endpoint, {
    method,
    headers: payload === undefined ? {} : { 'Content-Type': 'application/json' },
    body: payload === undefined ? undefined : JSON.stringify(payload)
  });
  const result = await response.json();
  assert(response.ok, `${method} ${endpoint} 失败（HTTP ${response.status}）：${JSON.stringify(result)}`);
  return result;
}

const variants = [
  {
    id: 'orders-default', name: '默认订单', status: 200,
    body: { user_id: 0, orders: [], source: 'default' }
  },
  {
    id: 'orders-found', name: '订单查询成功', status: 200,
    body: { user_id: 42, orders: [{ id: 'ord-1001', total: 88 }], source: 'matched' }
  },
  {
    id: 'orders-empty', name: '暂无订单', status: 200,
    body: { user_id: 42, orders: [], source: 'matched' }
  },
  {
    id: 'orders-failed', name: '账户不可用', status: 422,
    body: { code: 'ACCOUNT_UNAVAILABLE', message: '账户不可用', source: 'matched' }
  }
];

(async () => {
  const smokeDirectory = fs.mkdtempSync(path.join(os.tmpdir(), 'mockdock-request-matching-smoke-'));
  const specPath = path.join(smokeDirectory, 'openapi.yaml');
  fs.writeFileSync(specPath, [
    'openapi: 3.0.3',
    'info:',
    '  title: 请求匹配浏览器烟测',
    "  version: '1.0.0'",
    'paths:',
    '  /api/orders:',
    '    post:',
    '      summary: 按用户编号查询订单',
    '      parameters:',
    '        - name: user_id',
    '          in: query',
    '          schema:',
    '            type: string',
    '        - name: X-Preview-Empty',
    '          in: header',
    '          schema:',
    '            type: string',
    '      requestBody:',
    '        required: true',
    '        content:',
    '          application/json:',
    '            schema:',
    '              type: object',
    '              example:',
    '                user_id: 42',
    '      responses:',
    "        '200':",
    '          description: 默认订单响应',
    '          content:',
    '            application/json:',
    '              example:',
    '                source: openapi-default',
    '  /api/legacy:',
    '    get:',
    '      summary: 未配置匹配规则的旧路由',
    '      responses:',
    "        '200':",
    '          description: 旧路由响应',
    '          content:',
    '            application/json:',
    '              example:',
    '                source: legacy',
    ''
  ].join('\n'), 'utf8');

  const { child, ready } = startMockServer(specPath);
  let browser;
  try {
    const baseUrl = await ready;
    const routeId = 'POST /api/orders';
    for (const variant of variants) {
      await apiRequest(baseUrl, '/_mockdock/response-variants', 'POST', {
        route_id: routeId,
        variant: { ...variant, headers: {}, body_type: 'json' }
      });
    }

    browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
    const page = await browser.newPage();
    const pageErrors = [];
    const consoleErrors = [];
    const serverErrors = [];
    page.on('pageerror', error => pageErrors.push(error.message));
    page.on('console', message => {
      if (message.type() === 'error') consoleErrors.push(message.text());
    });
    page.on('response', response => {
      if (response.status() >= 500) {
        serverErrors.push(`${response.status()} ${response.url()}`);
      }
    });
    await page.goto(baseUrl, { waitUntil: 'domcontentloaded' });
    await page.locator('#routes button.route').filter({ hasText: '/api/orders' }).click();
    const rulesPanel = page.locator('#request-response-rules');
    await rulesPanel.waitFor();

    const addRule = rulesPanel.getByRole('button', { name: '新增规则' });
    await addRule.click();
    await addRule.click();
    await addRule.click();
    const userRule = rulesPanel.locator('.rule-card').nth(0);
    await userRule.getByLabel('规则名称').fill('用户 42 的订单');
    await userRule.getByLabel('条件来源').nth(0).selectOption('query');
    await userRule.getByLabel('条件名称或 JSON 路径').fill('user_id');
    await userRule.getByLabel('条件比较值').fill('42');
    await userRule.getByRole('button', { name: '添加条件' }).click();
    const methodCondition = userRule.locator('.rule-condition').nth(1);
    await methodCondition.getByLabel('条件来源').selectOption('method');
    assert.equal(await methodCondition.getByLabel('条件名称或 JSON 路径').isHidden(), true);
    assert.equal(await methodCondition.getByLabel('条件操作').isHidden(), true);
    await methodCondition.getByLabel('HTTP 请求方法').fill('GET');
    await userRule.getByLabel('规则返回的响应变体').selectOption('orders-found');

    const emptyRule = rulesPanel.locator('.rule-card').nth(1);
    await emptyRule.getByLabel('规则名称').fill('空数据演示');
    await emptyRule.getByLabel('条件来源').selectOption('header');
    await emptyRule.getByLabel('条件名称或 JSON 路径').fill('X-Preview-Empty');
    await emptyRule.getByLabel('条件操作').selectOption('exists');
    await emptyRule.getByLabel('规则返回的响应变体').selectOption('orders-empty');

    const failedRule = rulesPanel.locator('.rule-card').nth(2);
    await failedRule.getByLabel('规则名称').fill('业务失败演示');
    await failedRule.getByLabel('条件来源').selectOption('json');
    await failedRule.getByLabel('条件名称或 JSON 路径').fill('user_id');
    await failedRule.getByLabel('条件比较值').fill('13');
    await failedRule.getByLabel('规则返回的响应变体').selectOption('orders-failed');
    await rulesPanel.getByLabel('默认响应').selectOption('orders-default');
    const saveRules = async () => {
      await rulesPanel.getByRole('button', { name: '保存规则' }).click();
      await rulesPanel.getByText('规则和默认响应已保存').waitFor();
    };
    await saveRules();
    const savedConfiguration = await apiRequest(baseUrl, '/_mockdock/request-response-rules');
    const savedUserRule = savedConfiguration.routes
      .find(route => route.id === routeId)
      .rules.find(rule => rule.name === '用户 42 的订单');
    assert.deepEqual(savedUserRule.conditions[1], {
      source: 'method', op: 'equals', value: 'GET'
    });

    const sendViaPage = async ({ query = {}, headers = {}, body }, expected) => {
      assert.equal(await page.locator('#scenario-select').inputValue(), '');
      await page.locator('[data-location=\"query\"][data-name=\"user_id\"]').fill(query.user_id || '');
      await page.locator('[data-location=\"header\"][data-name=\"X-Preview-Empty\"]').fill(headers['X-Preview-Empty'] || '');
      await page.locator('#request-body-input').fill(JSON.stringify(body));
      await page.locator('#detail .actions button.send').click();
      await page.waitForFunction(status => {
        const text = document.querySelector('#response-status')?.textContent || '';
        return text.startsWith(status + ' ');
      }, expected.status);
      assert.deepEqual(JSON.parse(await page.locator('#detail > section.response > pre').innerText()), expected.body);
      assert.match(await page.locator('.response-rule-info').innerText(), expected.rule);
    };

    await sendViaPage(
      { query: { user_id: '42' }, body: { user_id: 42 } },
      { status: 200, body: variants[0].body, rule: /未命中规则，使用默认响应/ }
    );
    await methodCondition.getByLabel('HTTP 请求方法').fill('POST');
    await saveRules();

    await sendViaPage(
      { query: { user_id: '42' }, body: { user_id: 42 } },
      { status: 200, body: variants[1].body, rule: /命中规则：用户 42 的订单/ }
    );
    await userRule.locator('.rule-enabled input').uncheck();
    await saveRules();
    await sendViaPage(
      { query: { user_id: '42' }, body: { user_id: 42 } },
      { status: 200, body: variants[0].body, rule: /未命中规则，使用默认响应/ }
    );
    await userRule.locator('.rule-enabled input').check();
    await saveRules();
    await sendViaPage(
      { headers: { 'X-Preview-Empty': 'yes' }, body: { user_id: 7 } },
      { status: 200, body: variants[2].body, rule: /命中规则：空数据演示/ }
    );
    const failedResponse = await fetch(baseUrl + '/api/orders', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_id: 13 })
    });
    assert.equal(failedResponse.status, 422);
    assert.deepEqual(await failedResponse.json(), variants[3].body);
    assert.equal(failedResponse.headers.get('x-mockdock-match-source'), 'rule');
    assert.ok(failedResponse.headers.get('x-mockdock-matched-rule-id'));

    // 同时满足两条规则时，调整顺序必须改变实际返回的响应。
    await rulesPanel.locator('.rule-card').nth(1).getByRole('button', { name: '上移' }).click();
    await saveRules();
    await sendViaPage(
      { query: { user_id: '42' }, headers: { 'X-Preview-Empty': 'yes' }, body: { user_id: 42 } },
      { status: 200, body: variants[2].body, rule: /命中规则：空数据演示/ }
    );
    await sendViaPage(
      { query: { user_id: '404' }, body: { user_id: 7 } },
      { status: 200, body: variants[0].body, rule: /命中场景：默认订单/ }
    );

    // 刷新后仍须使用已保存的规则顺序和默认响应。
    await page.reload({ waitUntil: 'domcontentloaded' });
    await page.locator('#routes button.route').filter({ hasText: '/api/orders' }).click();
    const reloadedRules = page.locator('#request-response-rules');
    await reloadedRules.waitFor();
    assert.equal(await reloadedRules.locator('.rule-card').first().getByLabel('规则名称').inputValue(), '空数据演示');
    await sendViaPage(
      { query: { user_id: '404' }, body: { user_id: 7 } },
      { status: 200, body: variants[0].body, rule: /命中场景：默认订单/ }
    );

    const removeRule = rulesPanel.getByRole('button', { name: '删除规则' });
    while (await removeRule.count()) await removeRule.first().click();
    await saveRules();
    await sendViaPage(
      { query: { user_id: '42' }, body: { user_id: 42 } },
      { status: 200, body: variants[0].body, rule: /未命中规则，使用默认响应/ }
    );
    await page.reload({ waitUntil: 'domcontentloaded' });
    await page.locator('#routes button.route').filter({ hasText: '/api/orders' }).click();
    assert.equal(await page.locator('#scenario-select').inputValue(), '');

    const legacyResponse = await fetch(baseUrl + '/api/legacy');
    assert.equal(legacyResponse.status, 200);
    assert.deepEqual(await legacyResponse.json(), { source: 'legacy' });
    assert.deepEqual(pageErrors, []);
    assert.deepEqual(consoleErrors, []);
    assert.deepEqual(serverErrors, []);
    console.log('请求匹配浏览器烟测通过：网页条件编辑、三类业务响应、规则排序、默认回退及旧路由均正常。');
  } finally {
    if (browser) await browser.close();
    await stopMockServer(child);
    fs.rmSync(smokeDirectory, { recursive: true, force: true });
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
