const assert = require('node:assert/strict');
const { spawn, execFileSync } = require('node:child_process');
const path = require('node:path');
const { chromium } = require('playwright');

const root = path.resolve(__dirname, '../..');
const specPath = path.join(root, 'examples/openapi.yaml');

function startMockServer() {
  const child = spawn(process.env.PYTHON || 'python3', [
    '-u', '-m', 'mockdock', '--spec', specPath,
    '--host', '127.0.0.1', '--port', process.env.MOCKDOCK_PORT || '0'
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

(async () => {
  const { child, ready } = startMockServer();
  let browser;
  try {
    const baseUrl = await ready;
    await waitForServer(baseUrl);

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
      if (response.status() >= 500) serverErrors.push(`${response.status()} ${response.url()}`);
    });

    await page.goto(`${baseUrl}/`, { waitUntil: 'domcontentloaded' });
    await page.locator('#routes button.route:has(.method:text-is("GET")):has(.route-path:text-is("/users"))').click();
    await page.locator('#request-send-button').click();
    await page.waitForFunction(() => /200/.test(document.querySelector('#response-status')?.textContent || ''));
    await page.waitForFunction(() => {
      const preview = document.querySelector('#request-code-preview')?.textContent || '';
      return preview.startsWith('curl -X GET ');
    });

    const curlExample = await page.locator('#request-code-preview').innerText();
    const urlMatch = curlExample.match(/^curl -X GET '([^']+)'/m);
    assert(urlMatch, `generated cURL command should contain a quoted URL: ${curlExample}`);
    const expectedUrl = `${baseUrl}/users?__scenario=success`;
    assert.equal(urlMatch[1], expectedUrl, 'generated cURL should contain one service origin and the route path');

    const curlOutput = execFileSync('curl', ['--max-time', '3', '-sS', '-i', urlMatch[1]], { encoding: 'utf8' });
    assert.match(curlOutput, /HTTP\/1\.[01] 200/);
    assert.match(curlOutput, /"name": "林晓"/);
    assert.deepEqual(pageErrors, [], 'the management page should not raise JavaScript errors');
    assert.deepEqual(consoleErrors, [], 'the management page should not log console errors');
    assert.deepEqual(serverErrors, [], 'the management page should not receive HTTP 5xx responses');

    console.log(`Code-example URL E2E smoke passed: ${urlMatch[1]} returned HTTP 200 via curl.`);
  } finally {
    if (browser) await browser.close();
    await stopMockServer(child);
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
