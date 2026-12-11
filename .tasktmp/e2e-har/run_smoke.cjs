const fs = require('fs');
const path = require('path');
const { spawn, spawnSync } = require('child_process');
const net = require('net');
const { chromium } = require('../../tests/browser/node_modules/playwright');
const dir = __dirname;
const repo = process.cwd();
const harPath = path.join(dir, 'browser-network.har');
const specPath = path.join(dir, 'openapi.json');
fs.writeFileSync(specPath, JSON.stringify({openapi:'3.0.0', info:{title:'HAR Smoke', version:'1.0.0'}, paths:{'/seed':{get:{responses:{'200':{description:'ready', content:{'application/json':{example:{ok:true}}}}}}}}}));

async function reservePort() {
  const server = net.createServer();
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const port = server.address().port;
  await new Promise(resolve => server.close(resolve));
  return port;
}
async function waitReady(url, child, label) {
  const deadline = Date.now() + 15000;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) throw new Error(`${label} exited with ${child.exitCode}`);
    try {
      const response = await fetch(url);
      if (response.ok) return;
    } catch {}
    await new Promise(resolve => setTimeout(resolve, 100));
  }
  throw new Error(`${label} did not become ready`);
}
function start(command, args, options = {}) {
  const child = spawn(command, args, {cwd: repo, stdio: ['ignore', 'ignore', 'inherit'], ...options});
  let errorOutput = '';
  child.stderr?.on('data', chunk => { errorOutput += chunk.toString(); });
  child.on('exit', code => { child.exitCode = code; });
  return {child, getError: () => errorOutput};
}
(async () => {
  let site, app, browser;
  try {
    const sitePort = await reservePort();
    site = start('python3', [path.join(dir, 'sample_site.py')], {env: {...process.env, PORT: String(sitePort)}});
    await waitReady(`http://127.0.0.1:${sitePort}/`, site.child, 'sample site');

    browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
    const capture = await browser.newContext({recordHar: {path: harPath, mode: 'full', content: 'embed'}});
    const capturePage = await capture.newPage();
    await capturePage.goto(`http://127.0.0.1:${sitePort}/`, {waitUntil: 'networkidle'});
    await capturePage.locator('#done').waitFor({state: 'visible'});
    await capturePage.waitForFunction(() => document.querySelector('#done').textContent.startsWith('已完成 201 204 202'));
    await capture.close();

    const har = JSON.parse(fs.readFileSync(harPath, 'utf8'));
    const apiEntries = har.log.entries.filter(entry => new URL(entry.request.url).pathname.startsWith('/api/'));
    const catalog = apiEntries.find(entry => new URL(entry.request.url).pathname === '/api/catalog');
    const noContent = apiEntries.find(entry => new URL(entry.request.url).pathname === '/api/no-content');
    const readme = apiEntries.find(entry => new URL(entry.request.url).pathname === '/api/readme');
    if (!catalog || catalog.response.status !== 201 || !catalog.response.content || typeof catalog.response.content.text !== 'string') {
      throw new Error('Chromium HAR is missing the catalog response body or status');
    }
    if (!readme || readme.response.status !== 202 || readme.response.content?.text !== '这是来自真实浏览器网络记录的纯文本响应。') {
      throw new Error('Chromium HAR is missing the readme response body or status');
    }

    const appPort = await reservePort();
    app = start('python3', ['-m', 'mockdock', '--文档', specPath, '--主机', '127.0.0.1', '--端口', String(appPort)]);
    const appUrl = `http://127.0.0.1:${appPort}`;
    await waitReady(appUrl, app.child, 'Mockdock');
    const page = await browser.newPage();
    await page.goto(appUrl, {waitUntil: 'networkidle'});
    await page.locator('#import-tab').click();
    await page.locator('#har-file').setInputFiles(harPath);
    await page.locator('#har-preview-button').click();
    await page.waitForFunction(() => document.querySelector('#har-status').textContent.includes('已读取'));
    const previewStatus = await page.locator('#har-status').innerText();
    const rowText = await page.locator('#har-entries').innerText();
    if (!rowText.includes('/api/catalog') || !rowText.includes('Filter coffee') || !rowText.includes('/api/readme') || !rowText.includes('这是来自真实浏览器网络记录的纯文本响应。')) throw new Error('HAR preview did not show the catalog and readme routes with their response bodies');
    const rowIndexFor = async path => page.locator('#har-entries tr').evaluateAll((rows, expectedPath) => rows.findIndex(row => row.cells[2]?.textContent.trim() === expectedPath), path);
    const noContentIndex = await rowIndexFor('/api/no-content');
    const noContentRow = noContentIndex < 0 ? null : page.locator('#har-entries tr').nth(noContentIndex);
    const missingBodyVisible = Boolean(noContentRow) && (await noContentRow.innerText()).includes('HAR 未包含响应正文');
    const missingCheckboxDisabled = Boolean(noContentRow) && await noContentRow.locator('input[type=checkbox]').isDisabled().catch(() => false);
    const catalogIndex = await rowIndexFor('/api/catalog');
    const readmeIndex = await rowIndexFor('/api/readme');
    if (catalogIndex < 0 || readmeIndex < 0) throw new Error('HAR preview has no exact catalog or readme route');
    await page.locator('#har-entries input[type=checkbox]:not(:disabled)').evaluateAll(inputs => inputs.forEach(input => { input.checked = false; input.dispatchEvent(new Event('change', {bubbles:true})); }));
    await page.locator('#har-entries tr').nth(catalogIndex).locator('input[type=checkbox]').check();
    await page.locator('#har-entries tr').nth(readmeIndex).locator('input[type=checkbox]').check();
    await page.locator('#har-save-button').click();
    await page.waitForFunction(() => document.querySelector('#har-status').textContent.includes('路由已保存'));

    const query = '?category=coffee&tag=dark&tag=whole';
    const curl = spawnSync('curl', ['--silent', '--show-error', '--include', `${appUrl}/api/catalog${query}`], {encoding:'utf8'});
    if (curl.status !== 0) throw new Error(`curl failed with status ${curl.status}`);
    const response = curl.stdout.replace(/\r/g, '');
    const splitAt = response.indexOf('\n\n');
    if (splitAt < 0) throw new Error('curl response has no header/body separator');
    const headers = response.slice(0, splitAt);
    const body = response.slice(splitAt + 2).trim();
    const status = Number((headers.match(/^HTTP\/[^ ]+ (\d+)/m) || [])[1]);
    const contentType = (headers.match(/^Content-Type:\s*(.+)$/im) || [])[1];
    const expectedBody = JSON.parse(catalog.response.content.text);
    if (status !== 201) throw new Error(`curl expected status 201, received ${status}`);
    if (!contentType || !contentType.toLowerCase().includes('application/json')) throw new Error(`curl expected JSON Content-Type, received ${contentType}`);
    if (JSON.stringify(JSON.parse(body)) !== JSON.stringify(expectedBody)) throw new Error('curl response body differs from browser HAR response');

    const textCurl = spawnSync('curl', ['--silent', '--show-error', '--include', `${appUrl}/api/readme`], {encoding:'utf8'});
    if (textCurl.status !== 0) throw new Error(`text curl failed with status ${textCurl.status}`);
    const textResponse = textCurl.stdout.replace(/\r/g, '');
    const textSplitAt = textResponse.indexOf('\n\n');
    if (textSplitAt < 0) throw new Error('text curl response has no header/body separator');
    const textHeaders = textResponse.slice(0, textSplitAt);
    const textBody = textResponse.slice(textSplitAt + 2).trim();
    const textStatus = Number((textHeaders.match(/^HTTP\/[^ ]+ (\d+)/m) || [])[1]);
    const textContentType = (textHeaders.match(/^Content-Type:\s*(.+)$/im) || [])[1];
    if (textStatus !== 202) throw new Error(`text curl expected status 202, received ${textStatus}`);
    if (textContentType !== 'text/plain; charset=utf-8') throw new Error(`text curl expected text/plain; charset=utf-8, received ${textContentType}`);
    if (textBody !== readme.response.content.text) throw new Error('text curl response body differs from browser HAR response');

    const storePath = `${specPath}.mockdock-har.json`;
    const stored = fs.readFileSync(storePath, 'utf8');
    const credentialValuesAbsent = !/har-private-token|har-private-cookie|har-private-set-cookie/.test(stored);
    const rawHarNotStored = !fs.existsSync(`${storePath}.source.har`);
    if (!credentialValuesAbsent) throw new Error('Imported route store contains a HAR credential value');
    if (!rawHarNotStored) throw new Error('Raw HAR was stored as an extra copy');
    console.log(JSON.stringify({
      browser: 'Chromium',
      harEntries: apiEntries.length,
      catalogStatus: catalog.response.status,
      catalogHasBody: true,
      readmeStatus: readme.response.status,
      readmeContentType: readme.response.content.mimeType,
      readmeHasBody: true,
      missingBodyPreview: missingBodyVisible,
      browser204EmptyBodyRecorded: Boolean(noContent) && noContent.response.status === 204 && noContent.response.content.text === '',
      missingBodyDisabled: missingCheckboxDisabled,
      previewStatus,
      importedRouteCount: 2,
      curlStatus: status,
      curlContentType: contentType,
      curlBodyMatchesHar: true,
      textCurlStatus: textStatus,
      textCurlContentType,
      textCurlBodyMatchesHar: true,
      credentialValuesAbsent,
      rawHarNotStored
    }, null, 2));
    await page.close();
  } catch (error) {
    console.error(error.stack || error.message);
    process.exitCode = 1;
  } finally {
    if (browser) await browser.close().catch(() => {});
    for (const proc of [site?.child, app?.child]) {
      if (proc && proc.exitCode === null) proc.kill('SIGTERM');
    }
  }
})();
