const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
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

async function waitForServer(baseUrl) {
  for (let attempt = 0; attempt < 50; attempt += 1) {
    try {
      if ((await fetch(`${baseUrl}/`)).ok) return;
    } catch {}
    await new Promise(resolve => setTimeout(resolve, 100));
  }
  throw new Error('Mock server did not accept HTTP requests');
}

function writeSpec(specPath, title, routePath, responseBody) {
  fs.writeFileSync(specPath, JSON.stringify({
    openapi: '3.0.3',
    info: { title, version: '1.0.0' },
    paths: {
      [routePath]: {
        get: {
          summary: title,
          responses: {
            '200': {
              description: 'Smoke-test response',
              content: { 'application/json': { example: responseBody } }
            }
          }
        }
      }
    }
  }), 'utf8');
}

function captureBrowserErrors(page, label, errors) {
  page.on('pageerror', error => errors.push(`${label} page error: ${error.message}`));
  page.on('console', message => {
    if (message.type() === 'error') errors.push(`${label} console error: ${message.text()}`);
  });
  page.on('response', response => {
    if (response.status() >= 500) errors.push(`${label} HTTP ${response.status()}: ${response.url()}`);
  });
}

(async () => {
  const smokeDirectory = fs.mkdtempSync(path.join(os.tmpdir(), 'mockdock-route-collection-transfer-smoke-'));
  const sourcePath = '/api/transfer-smoke';
  const sourceBody = { source: 'route-collection-transfer-smoke' };
  const targetPath = '/api/target-only';
  const sourceSpec = path.join(smokeDirectory, 'source.json');
  const targetSpec = path.join(smokeDirectory, 'target.json');
  writeSpec(sourceSpec, 'Route collection transfer source', sourcePath, sourceBody);
  writeSpec(targetSpec, 'Route collection transfer target', targetPath, { target: true });

  const source = startMockServer(sourceSpec);
  const target = startMockServer(targetSpec);
  let browser;
  try {
    const [sourceUrl, targetUrl] = await Promise.all([source.ready, target.ready]);
    await Promise.all([waitForServer(sourceUrl), waitForServer(targetUrl)]);

    browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
    const context = await browser.newContext({ acceptDownloads: true });
    const browserErrors = [];
    const sourcePage = await context.newPage();
    captureBrowserErrors(sourcePage, 'source', browserErrors);
    await sourcePage.goto(sourceUrl, { waitUntil: 'domcontentloaded' });
    const sourceRoute = sourcePage.locator('#route-collection-routes .route-collection-item')
      .filter({ hasText: sourcePath });
    await sourceRoute.waitFor({ state: 'visible' });

    const downloadPromise = sourcePage.waitForEvent('download');
    await sourcePage.locator('#route-collection-export-button').click();
    const download = await downloadPromise;
    assert.equal(download.suggestedFilename(), 'mockdock-route-collection.json');
    const bundlePath = path.join(smokeDirectory, download.suggestedFilename());
    await download.saveAs(bundlePath);
    const bundle = JSON.parse(fs.readFileSync(bundlePath, 'utf8'));
    assert.equal(bundle.format, 'mockdock-route-collection');
    assert(bundle.routes.some(item => item.route?.method === 'GET' && item.route?.path === sourcePath));

    const targetPage = await context.newPage();
    captureBrowserErrors(targetPage, 'target', browserErrors);
    await targetPage.goto(targetUrl, { waitUntil: 'domcontentloaded' });
    const targetRoute = targetPage.locator('#route-collection-routes .route-collection-item')
      .filter({ hasText: targetPath });
    await targetRoute.waitFor({ state: 'visible' });
    assert.equal(await targetPage.locator('#route-collection-routes .route-collection-item').count(), 1);

    const routeCollectionFile = targetPage.locator('#route-collection-file');
    await routeCollectionFile.setInputFiles(bundlePath);
    const importButton = targetPage.locator('#route-collection-import-button');
    await importButton.waitFor({ state: 'enabled' });
    await importButton.click();
    const routeCollectionStatus = targetPage.locator('#route-collection-status');
    await routeCollectionStatus.getByText(/已导入 1 条路由；当前集合共 2 条。/).waitFor();
    const importedRoute = targetPage.locator('#route-collection-routes .route-collection-item')
      .filter({ hasText: sourcePath });
    await importedRoute.waitFor({ state: 'visible' });
    await targetRoute.waitFor({ state: 'visible' });
    assert.equal(await targetPage.locator('#route-collection-routes .route-collection-item').count(), 2);
    await targetPage.waitForFunction(() => {
      const file = document.querySelector('#route-collection-file');
      const button = document.querySelector('#route-collection-import-button');
      return file && file.files.length === 0 && button && button.disabled;
    });
    assert.equal(await routeCollectionFile.evaluate(file => file.files.length), 0);
    assert.equal(await importButton.isDisabled(), true);

    const registeredRoutes = await targetPage.evaluate(async () => {
      const response = await fetch('/_mockdock/routes');
      if (!response.ok) throw new Error(`HTTP ${response.status} reading route list`);
      return response.json();
    });
    assert(registeredRoutes.routes.some(route => route.id === `GET ${targetPath}`));
    assert(registeredRoutes.routes.some(route => route.id === `GET ${sourcePath}`));
    const importedResponse = await targetPage.evaluate(async routePath => {
      const result = await fetch(routePath);
      return { status: result.status, body: await result.json() };
    }, sourcePath);
    assert.deepEqual(importedResponse, { status: 200, body: sourceBody });
    const originalResponse = await targetPage.evaluate(async routePath => {
      const result = await fetch(routePath);
      return { status: result.status, body: await result.json() };
    }, targetPath);
    assert.deepEqual(originalResponse, { status: 200, body: { target: true } });
    assert.deepEqual(browserErrors, [], 'route collection pages should not emit browser or server errors');

    console.log('Route-collection transfer E2E smoke passed: export, file import, and destination route listing.');
  } finally {
    if (browser) await browser.close();
    await Promise.all([stopMockServer(source.child), stopMockServer(target.child)]);
    fs.rmSync(smokeDirectory, { recursive: true, force: true });
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
