#!/usr/bin/env python3
"""Exercise request-log cURL copy, replay, and sensitive-value redaction."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


STARTUP_TIMEOUT_SECONDS = 10
BROWSER_TIMEOUT_SECONDS = 60
AUTHORIZATION_SENTINEL = "curl-copy-auth-secret-sentinel"
QUERY_SENTINEL = "curl-copy-query-secret-sentinel"
BODY_SENTINEL = "curl-copy-body-secret-sentinel"
COOKIE_SENTINEL = "curl-copy-cookie-secret-sentinel"


NODE_SMOKE = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const { execFileSync } = require('node:child_process');
const { chromium } = require('playwright');

const baseUrl = process.argv[1];
const screenshotPath = process.argv[2];
const secrets = [
  'curl-copy-auth-secret-sentinel',
  'curl-copy-query-secret-sentinel',
  'curl-copy-body-secret-sentinel',
  'curl-copy-cookie-secret-sentinel'
];
const queryValues = ['第一 值', `第二'引号 "quote"`];
const bodyMessage = `你好，开发者 says "星河" and 'Mockdock' with spaces`;
const expectedBody = { message: bodyMessage, api_token: '[已脱敏]' };

async function readLog(page) {
  const response = await page.evaluate(async () => {
    const result = await fetch('/_mockdock/request-log');
    return { status: result.status, payload: await result.json() };
  });
  assert.equal(response.status, 200, 'request log API returns HTTP 200');
  return response.payload;
}

async function assertPageRedacted(page) {
  const pageContents = await page.evaluate(() => [
    document.documentElement.outerHTML,
    document.body.innerText,
    ...[...document.querySelectorAll('input, textarea, select')].map(control => control.value)
  ].join('\n'));
  for (const secret of secrets) {
    assert(!pageContents.includes(secret), `management page does not expose ${secret}`);
  }
}

(async () => {
  let browser;
  try {
    browser = await chromium.launch({
      headless: true,
      executablePath: process.env.MOCKDOCK_CHROMIUM_EXECUTABLE,
      args: ['--no-sandbox']
    });
    const context = await browser.newContext();
    await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: baseUrl });
    const page = await context.newPage();
    const pageErrors = [];
    page.on('pageerror', error => pageErrors.push(error.message));
    page.on('console', message => {
      if (message.type() === 'error') pageErrors.push(message.text());
    });
    page.on('response', response => {
      if (response.status() >= 500) pageErrors.push(`HTTP ${response.status()} ${response.url()}`);
    });
    await page.goto(baseUrl, { waitUntil: 'domcontentloaded' });
    await page.locator('#request-log-tab').click();
    await page.waitForFunction(() => document.querySelectorAll('#request-log-list .request-record').length === 3);

    const initialLog = await readLog(page);
    assert.equal(initialLog.requests.length, 3, 'the real requests are logged before replay');
    for (const secret of secrets) {
      assert(!JSON.stringify(initialLog).includes(secret), `request log API does not expose ${secret}`);
    }
    const initialRecord = initialLog.requests.find(request => request.query.kind === undefined);
    assert(initialRecord, 'the Unicode and quote request is recorded');
    assert.equal(initialRecord.method, 'POST');
    assert.equal(initialRecord.path, '/api/curl-copy');
    assert.deepEqual(initialRecord.query, {
      tag: queryValues,
      access_token: '[已脱敏]'
    });
    assert.deepEqual(initialRecord.body, {
      message: bodyMessage,
      api_token: '[已脱敏]'
    });
    assert.equal(
      Object.entries(initialRecord.headers).find(([name]) => name.toLowerCase() === 'authorization')?.[1],
      '[已脱敏]'
    );
    assert.equal(
      Object.entries(initialRecord.headers).find(([name]) => name.toLowerCase() === 'cookie')?.[1],
      '[已脱敏]'
    );

    const binaryRecord = initialLog.requests.find(request => request.query.kind?.[0] === 'binary');
    const oversizedRecord = initialLog.requests.find(request => request.query.kind?.[0] === 'oversized');
    assert(binaryRecord && oversizedRecord, 'binary and oversized requests are recorded');
    for (const request of [binaryRecord, oversizedRecord]) {
      assert.equal(request.body, null, 'unsupported request bodies are not retained');
      assert.equal(request.body_replayable, false, 'unsupported request bodies are marked non-replayable');
      assert(request.body_replay_reason, 'unsupported request bodies include a Chinese explanation');
    }

    const records = page.locator('#request-log-list .request-record');
    const record = records.filter({ hasText: '/api/curl-copy' }).filter({ hasText: queryValues[0] }).first();
    await record.locator('summary').click();
    const renderedDetails = await record.locator('.request-log-detail').evaluateAll(sections =>
      sections.map(section => section.querySelector('pre')?.textContent || '').join('\n')
    );
    assert(renderedDetails.includes('[已脱敏]'), 'request details visibly mark sensitive values redacted');
    for (const secret of secrets) {
      assert(!renderedDetails.includes(secret), `request details do not expose ${secret}`);
    }
    await assertPageRedacted(page);

    await page.screenshot({ path: screenshotPath, fullPage: true });
    const screenshot = fs.readFileSync(screenshotPath);
    assert(screenshot.subarray(0, 8).equals(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10])),
      'request-log screenshot is a valid PNG');
    assert(screenshot.length > 1000, 'request-log screenshot contains the rendered record');
    for (const secret of secrets) {
      assert(!screenshot.includes(Buffer.from(secret)), `screenshot bytes do not contain ${secret}`);
    }

    const copyButton = record.locator('.request-log-curl-copy');
    assert.match(await copyButton.textContent(), /含脱敏/, 'copy button warns about redacted values');
    await page.evaluate(() => navigator.clipboard.writeText(''));
    await copyButton.click();
    await page.waitForFunction(async () => (await navigator.clipboard.readText()).startsWith("curl -X 'POST'"));
    const copiedCurl = await page.evaluate(() => navigator.clipboard.readText());
    assert(copiedCurl.includes(`${baseUrl}/api/curl-copy`), 'copied cURL targets the current Mockdock server');
    assert(copiedCurl.includes('tag=%E7%AC%AC%E4%B8%80+%E5%80%BC&tag=%E7%AC%AC%E4%BA%8C%27%E5%BC%95%E5%8F%B7+%22quote%22'), 'copied cURL retains repeated query values');
    assert(copiedCurl.includes(encodeURIComponent('[已脱敏]')), 'copied cURL uses a redacted query placeholder');
    assert(copiedCurl.includes('你好，开发者 says \\"星河\\"'), 'copied cURL retains Chinese and double quotes in the JSON body');
    assert(copiedCurl.includes('Mockdock') && copiedCurl.includes('with spaces'), 'copied cURL retains the single-quoted text and spaces in the JSON body');
    assert(copiedCurl.includes('api_token'), 'copied cURL retains the JSON request body');
    assert(copiedCurl.includes('[已脱敏]'), 'copied cURL marks sensitive values redacted');
    assert(copiedCurl.includes("Cookie: [已脱敏]"), 'copied cURL replaces Cookie values with a placeholder');
    for (const secret of secrets) {
      assert(!copiedCurl.includes(secret), `copied cURL does not expose ${secret}`);
    }

    const replayOutput = execFileSync('sh', ['-c', copiedCurl], {
      cwd: process.cwd(),
      encoding: 'utf8',
      timeout: 10000
    });
    assert.deepEqual(JSON.parse(replayOutput), { accepted: true }, 'copied cURL executes successfully');

    const replayLog = await readLog(page);
    for (const secret of secrets) {
      assert(!JSON.stringify(replayLog).includes(secret), `request log does not expose ${secret} after replay`);
    }
    assert.equal(replayLog.requests.length, 4, 'the copied cURL replay reaches the real mock service');
    const replayRecord = replayLog.requests[0];
    assert.equal(replayRecord.method, 'POST', 'copied cURL preserves the method');
    assert.equal(replayRecord.path, '/api/curl-copy', 'copied cURL preserves the path');
    assert.deepEqual(replayRecord.query, {
      tag: queryValues,
      access_token: '[已脱敏]'
    }, 'copied cURL preserves repeated and redacted query values');
    assert.deepEqual(replayRecord.body, {
      message: bodyMessage,
      api_token: '[已脱敏]'
    }, 'copied cURL preserves the request body with sensitive values redacted');
    assert.equal(
      Object.entries(replayRecord.headers).find(([name]) => name.toLowerCase() === 'x-smoke-case')?.[1],
      'request header contains "quotes" \'single quotes\' with spaces',
      'copied cURL preserves the non-sensitive request header'
    );
    assert.equal(replayRecord.status, 201, 'copied cURL receives the configured mock response');

    for (const kind of ['binary', 'oversized']) {
      const unsupportedRecord = records.filter({ hasText: `kind=${kind}` }).first();
      await unsupportedRecord.locator('summary').click();
      const preview = unsupportedRecord.locator('.request-log-curl-preview');
      await preview.waitFor();
      const previewText = await preview.innerText();
      assert.match(previewText, /无法安全重放/);
      if (kind === 'binary') {
        assert.match(previewText, /二进制或多部分/);
      } else {
        assert.match(previewText, /超过日志保存上限/);
      }
      const unsupportedCopy = unsupportedRecord.locator('.request-log-curl-copy');
      assert.match(await unsupportedCopy.textContent(), /可能不完整/);
      await page.evaluate(() => navigator.clipboard.writeText(''));
      await unsupportedCopy.click();
      await page.waitForFunction(async () => (await navigator.clipboard.readText()).startsWith("curl -X 'POST'"));
      const unsupportedCommand = await page.evaluate(() => navigator.clipboard.readText());
      assert(!unsupportedCommand.includes('--data-raw'), `${kind} cURL does not fabricate a request body`);
      assert(!unsupportedCommand.includes('oversized-body-sentinel'));
      assert(!unsupportedCommand.includes('binary-body-sentinel'));
    }

    const incompleteRecords = await page.evaluate(async () => {
      await fetch('/_mockdock/request-log', { method: 'DELETE' });
      return (await (await fetch('/_mockdock/request-log')).json()).requests;
    });
    assert.deepEqual(incompleteRecords, [], 'the log can be cleared before unsupported-body checks');
    await page.evaluate(async () => {
      await fetch('/_mockdock/request-log', { method: 'DELETE' });
    });
    await assertPageRedacted(page);
    assert.deepEqual(pageErrors, [], 'browser console, page errors, and HTTP 5xx responses are absent');
    const evidence = JSON.stringify({
      entry: '#request-log-tab → request summary → .request-log-curl-copy',
      copied_curl: copiedCurl,
      curl_exit_code: 0,
      curl_stdout: replayOutput.trim(),
      received: {
        method: replayRecord.method,
        path: replayRecord.path,
        query: replayRecord.query,
        body: replayRecord.body,
        status: replayRecord.status
      },
      redaction: {
        checked_surfaces: ['request log API', 'request details', 'clipboard', 'replay log', 'screenshot'],
        secret_sentinels_absent: secrets.length,
        unsupported_bodies: ['binary', 'oversized']
      },
      browser_errors: pageErrors,
      screenshot: screenshotPath
    }, null, 2);
    for (const secret of secrets) {
      assert(!evidence.includes(secret), 'acceptance evidence does not expose sensitive values');
    }
    console.log('Request cURL copy evidence:\n' + evidence);
    console.log('Request cURL copy smoke passed: browser clipboard replay and redaction checks.');
  } finally {
    if (browser) await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
"""


def _write_spec(path: Path) -> None:
    path.write_text(
        """openapi: 3.0.3
info:
  title: Request cURL copy smoke test
  version: 1.0.0
paths:
  /api/curl-copy:
    post:
      summary: Verify copied cURL replay
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
      responses:
        '201':
          description: Request accepted
          content:
            application/json:
              schema:
                type: object
              example:
                accepted: true
""",
        encoding="utf-8",
    )


def _wait_for_server(process: subprocess.Popen[bytes], output_path: Path) -> str:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if process.poll() is not None:
            details = output_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"Mockdock exited before startup:\n{details}")
        output = output_path.read_bytes()
        marker = b"127.0.0.1:"
        start = output.find(marker)
        if start >= 0:
            port_start = start + len(marker)
            port_end = port_start
            while port_end < len(output) and output[port_end : port_end + 1].isdigit():
                port_end += 1
            if port_end > port_start:
                return f"http://127.0.0.1:{output[port_start:port_end].decode('ascii')}"
        time.sleep(0.05)
    details = output_path.read_text(encoding="utf-8", errors="replace")
    raise RuntimeError(f"Mockdock startup timed out:\n{details}")


def _stop_server(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=3)


def _check_browser_dependencies(root: Path) -> tuple[str, Path, Path]:
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("Node.js is required for the real-browser smoke test")
    if shutil.which("curl") is None:
        raise RuntimeError("curl is required to execute the copied cURL command")
    browser_directory = root / "tests" / "browser"
    result = subprocess.run(
        [node, "-e", "require.resolve('playwright')"],
        cwd=browser_directory,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            "Playwright is unavailable in tests/browser; install the declared browser "
            "test dependencies before running this smoke."
        )
    browser_result = subprocess.run(
        [
            node,
            "-e",
            "process.stdout.write(require('playwright').chromium.executablePath())",
        ],
        cwd=browser_directory,
        capture_output=True,
        text=True,
        check=False,
    )
    if browser_result.returncode != 0:
        raise RuntimeError(
            "Unable to locate the Chromium executable for tests/browser Playwright: "
            f"{browser_result.stderr.strip()}"
        )
    browser_executable = Path(browser_result.stdout.strip())
    if not browser_executable.is_file():
        python_browser_result = subprocess.run(
            [
                sys.executable,
                "-c",
                "from playwright.sync_api import sync_playwright; "
                "playwright = sync_playwright().start(); "
                "print(playwright.chromium.executable_path); playwright.stop()",
            ],
            capture_output=True,
            text=True,
            timeout=STARTUP_TIMEOUT_SECONDS,
            check=False,
        )
        python_browser_executable = Path(python_browser_result.stdout.strip())
        if python_browser_result.returncode != 0 or not python_browser_executable.is_file():
            raise RuntimeError(
                "Chromium is unavailable for both Node and Python Playwright; install "
                "the browser matching the CI Playwright dependency."
            )
        browser_executable = python_browser_executable
    return node, browser_directory, browser_executable


def _send_request(base_url: str, path: str, body: bytes, headers: dict[str, str]) -> None:
    request = Request(f"{base_url}{path}", data=body, headers=headers, method="POST")
    try:
        with urlopen(request, timeout=5) as response:
            payload = json.loads(response.read().decode("utf-8"))
            assert response.status == 201, f"Mock route returned HTTP {response.status}"
            assert payload == {"accepted": True}, f"Unexpected mock response: {payload!r}"
    except HTTPError as error:
        raise AssertionError(f"Mock route returned HTTP {error.code}: {error.read()!r}") from error


def _send_seed_requests(base_url: str) -> None:
    query = urlencode(
        [
            ("tag", "第一 值"),
            ("tag", '第二\'引号 "quote"'),
            ("access_token", QUERY_SENTINEL),
        ]
    )
    body = json.dumps(
        {
            "message": '你好，开发者 says "星河" and \'Mockdock\' with spaces',
            "api_token": BODY_SENTINEL,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    _send_request(
        base_url,
        f"/api/curl-copy?{query}",
        body,
        {
            "Authorization": f"Bearer {AUTHORIZATION_SENTINEL}",
            "Cookie": f"session={COOKIE_SENTINEL}",
            "Content-Type": "application/json",
            "X-Smoke-Case": 'request header contains "quotes" \'single quotes\' with spaces',
        },
    )
    _send_request(
        base_url,
        "/api/curl-copy?kind=binary",
        b"binary-body-sentinel\x00\xff",
        {"Content-Type": "application/octet-stream"},
    )
    _send_request(
        base_url,
        "/api/curl-copy?kind=oversized",
        json.dumps({"message": "oversized-body-sentinel", "padding": "x" * 70_000}).encode("utf-8"),
        {"Content-Type": "application/json"},
    )


def _run_browser_smoke(
    node: str,
    browser_directory: Path,
    browser_executable: Path,
    base_url: str,
    screenshot_path: Path,
    scratch: Path,
) -> None:
    environment = os.environ.copy()
    environment["MOCKDOCK_CHROMIUM_EXECUTABLE"] = str(browser_executable)
    environment["NODE_PATH"] = str(browser_directory / "node_modules")
    environment["TMPDIR"] = "."
    result = subprocess.run(
        [node, "-e", NODE_SMOKE, base_url, str(screenshot_path)],
        cwd=scratch,
        env=environment,
        capture_output=True,
        text=True,
        timeout=BROWSER_TIMEOUT_SECONDS,
        check=False,
    )
    if result.returncode != 0:
        details = "\n".join(part for part in (result.stdout.strip(), result.stderr.strip()) if part)
        raise RuntimeError(f"Browser cURL copy smoke failed:\n{details}")
    if result.stdout:
        print(result.stdout.strip())


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    node, browser_directory, browser_executable = _check_browser_dependencies(root)
    with tempfile.TemporaryDirectory(prefix="mockdock-request-curl-copy-") as temporary_directory:
        scratch = Path(temporary_directory)
        spec_path = scratch / "request-curl-copy-openapi.yaml"
        output_path = scratch / "server.log"
        screenshot_path = Path(tempfile.gettempdir()) / "mockdock-request-curl-copy-evidence.png"
        _write_spec(spec_path)
        environment = os.environ.copy()
        environment["TMPDIR"] = str(scratch)
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        with output_path.open("wb") as output:
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-u",
                    "-m",
                    "mockdock",
                    "--spec",
                    str(spec_path),
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "0",
                ],
                cwd=root,
                env=environment,
                stdout=output,
                stderr=subprocess.STDOUT,
            )
            try:
                base_url = _wait_for_server(process, output_path)
                _send_seed_requests(base_url)
                _run_browser_smoke(
                    node,
                    browser_directory,
                    browser_executable,
                    base_url,
                    screenshot_path,
                    scratch,
                )
                print(f"已保存脱敏浏览器截图：{screenshot_path}")
            finally:
                _stop_server(process)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, subprocess.TimeoutExpired, ValueError) as error:
        print(f"Request cURL copy smoke failed: {error}", file=sys.stderr)
        raise SystemExit(1)
