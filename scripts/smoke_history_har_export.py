#!/usr/bin/env python3
"""Smoke-test the request history HAR export through the management UI."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen


STARTUP_TIMEOUT_SECONDS = 10
REDACTED_VALUE = "[已脱敏]"
SECRETS = (
    "request-auth-secret",
    "request-cookie-secret",
    "request-query-token-secret",
    "request-body-api-key-secret",
    "request-body-password-secret",
    "response-header-token-secret",
    "response-cookie-secret",
    "response-body-api-key-secret",
    "response-body-password-secret",
)


def _write_spec(path: Path) -> None:
    path.write_text(
        """openapi: 3.0.3
info:
  title: Request history HAR export smoke test
  version: 1.0.0
paths:
  /api/history-har-export:
    post:
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
      x-mockdock-scenarios:
        default: export-smoke
        scenarios:
          export-smoke:
            status: 201
            headers:
              X-Response-Token: response-header-token-secret
              Set-Cookie: "session=response-cookie-secret; HttpOnly"
            body:
              accepted: true
              api_key: response-body-api-key-secret
              nested:
                password: response-body-password-secret
      responses:
        '201':
          description: Created
          content:
            application/json:
              schema:
                type: object
""",
        encoding="utf-8",
    )


def _wait_for_server(process: subprocess.Popen[bytes], output_path: Path) -> str:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    startup_pattern = re.compile(rb"127\.0\.0\.1:(\d+)/")
    while time.monotonic() < deadline:
        if process.poll() is not None:
            details = output_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"Mockdock exited before startup:\n{details}")
        match = startup_pattern.search(output_path.read_bytes())
        if match:
            return f"http://127.0.0.1:{int(match.group(1))}"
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


def _request(
    url: str,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, bytes]:
    request = Request(url, data=body, headers=headers or {}, method=method)
    try:
        with urlopen(request, timeout=5) as response:
            return response.status, response.read()
    except HTTPError as error:
        return error.code, error.read()


def _json_request(
    url: str,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, object]]:
    status, payload = _request(url, method, body, headers)
    decoded = json.loads(payload.decode("utf-8"))
    if not isinstance(decoded, dict):
        raise AssertionError(f"Expected a JSON object from {url}, got {decoded!r}")
    return status, decoded


def _header(headers: object, name: str) -> object:
    if not isinstance(headers, list):
        raise AssertionError(f"Expected a HAR header list, got {headers!r}")
    return next(
        (
            header.get("value")
            for header in headers
            if isinstance(header, dict)
            and isinstance(header.get("name"), str)
            and header["name"].lower() == name.lower()
        ),
        None,
    )


def _check_har(har: dict[str, object], base_url: str) -> None:
    log = har.get("log")
    assert isinstance(log, dict), f"HAR has no log object: {har!r}"
    assert log.get("version") == "1.2", f"Unexpected HAR version: {log!r}"
    creator = log.get("creator")
    assert isinstance(creator, dict) and creator.get("name") == "Mockdock", (
        f"Unexpected HAR creator: {creator!r}"
    )
    assert log.get("pages") == [], f"Unexpected HAR pages: {log.get('pages')!r}"
    entries = log.get("entries")
    assert isinstance(entries, list) and len(entries) == 1, (
        f"Expected one HAR entry, got {entries!r}"
    )

    entry = entries[0]
    assert isinstance(entry, dict), f"Unexpected HAR entry: {entry!r}"
    assert {
        "startedDateTime", "time", "request", "response", "cache", "timings"
    } <= entry.keys(), f"HAR entry is missing required fields: {entry!r}"
    request = entry.get("request")
    response = entry.get("response")
    assert isinstance(request, dict) and isinstance(response, dict), (
        f"HAR request or response is missing: {entry!r}"
    )
    assert {
        "method", "url", "httpVersion", "cookies", "headers", "queryString",
        "headersSize", "bodySize",
    } <= request.keys(), f"HAR request is missing required fields: {request!r}"
    assert {
        "status", "statusText", "httpVersion", "cookies", "headers", "content",
        "redirectURL", "headersSize", "bodySize",
    } <= response.keys(), f"HAR response is missing required fields: {response!r}"

    expected_path = "/api/history-har-export"
    assert request.get("method") == "POST", f"Unexpected HAR request method: {request!r}"
    parsed_url = urlsplit(str(request.get("url", "")))
    assert parsed_url.scheme == "http" and parsed_url.netloc == urlsplit(base_url).netloc, (
        f"Unexpected HAR request URL: {request.get('url')!r}"
    )
    assert parsed_url.path == expected_path, f"Unexpected HAR request path: {parsed_url.path!r}"
    assert parse_qs(parsed_url.query, keep_blank_values=True) == {
        "source": ["browser-smoke"],
        "token": [REDACTED_VALUE],
        "tag": ["first", "second"],
    }, f"Unexpected HAR request URL query: {parsed_url.query!r}"

    query_string = request.get("queryString")
    assert isinstance(query_string, list), f"Unexpected HAR queryString: {query_string!r}"
    assert query_string == [
        {"name": "source", "value": "browser-smoke"},
        {"name": "token", "value": REDACTED_VALUE},
        {"name": "tag", "value": "first"},
        {"name": "tag", "value": "second"},
    ], f"Unexpected HAR query parameters: {query_string!r}"

    request_headers = request.get("headers")
    assert _header(request_headers, "authorization") == REDACTED_VALUE, (
        f"Authorization header was not redacted: {request_headers!r}"
    )
    assert _header(request_headers, "cookie") == REDACTED_VALUE, (
        f"Cookie header was not redacted: {request_headers!r}"
    )
    post_data = request.get("postData")
    assert isinstance(post_data, dict), f"HAR request body is missing: {request!r}"
    request_body = json.loads(str(post_data.get("text", "")))
    assert request_body == {
        "event": "history-har-export-smoke",
        "api_key": REDACTED_VALUE,
        "nested": {"password": REDACTED_VALUE},
    }, f"HAR request body was incorrect or not redacted: {request_body!r}"

    assert response.get("status") == 201 and response.get("statusText") == "Created", (
        f"Unexpected HAR response status: {response!r}"
    )
    response_headers = response.get("headers")
    assert _header(response_headers, "x-response-token") == REDACTED_VALUE, (
        f"Sensitive response header was not redacted: {response_headers!r}"
    )
    assert _header(response_headers, "set-cookie") == REDACTED_VALUE, (
        f"Set-Cookie header was not redacted: {response_headers!r}"
    )
    content = response.get("content")
    assert isinstance(content, dict), f"HAR response content is missing: {response!r}"
    assert content.get("mimeType", "").startswith("application/json"), (
        f"Unexpected HAR response MIME type: {content!r}"
    )
    response_body = json.loads(str(content.get("text", "")))
    assert response_body == {
        "accepted": True,
        "api_key": REDACTED_VALUE,
        "nested": {"password": REDACTED_VALUE},
    }, f"HAR response body was incorrect or not redacted: {response_body!r}"

    serialized_har = json.dumps(har, ensure_ascii=False)
    for secret in SECRETS:
        assert secret not in serialized_har, f"Sensitive value leaked into HAR: {secret}"


def _browser_export(base_url: str, request_id: int, download_path: Path) -> None:
    browsers_path = Path.home() / ".cache" / "ms-playwright"
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers_path)
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError("Python Playwright is required for the HAR export UI smoke check") from error

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as error:
                raise RuntimeError(
                    f"Could not launch cached Playwright Chromium from {browsers_path}: {error}"
                ) from error

            try:
                page = browser.new_page(accept_downloads=True)
                console_errors: list[str] = []
                page_errors: list[str] = []
                server_errors: list[str] = []
                export_posts: list[dict[str, object]] = []
                page.on(
                    "console",
                    lambda message: console_errors.append(message.text)
                    if message.type == "error"
                    else None,
                )
                page.on("pageerror", lambda error: page_errors.append(str(error)))
                page.on(
                    "response",
                    lambda response: server_errors.append(f"{response.status} {response.url}")
                    if response.status >= 500
                    else None,
                )

                export_url = base_url + "/_mockdock/request-log/export"

                def capture_export_request(request: object) -> None:
                    if getattr(request, "url", None) != export_url:
                        return
                    if getattr(request, "method", None) != "POST":
                        return
                    raw_data = getattr(request, "post_data", None)
                    export_posts.append(json.loads(raw_data or "{}"))

                page.on("request", capture_export_request)
                page.goto(base_url, wait_until="domcontentloaded")
                page.locator("#request-log-tab").click()
                row = page.locator(
                    f'#request-log-list .request-record[data-request-id="{request_id}"]'
                )
                row.wait_for(state="visible", timeout=10000)
                row.locator("xpath=..").locator(".request-record-export-select").check()
                export_button = page.locator("#export-request-log-har")
                assert export_button.is_enabled(), "HAR export button stayed disabled after selection"
                with page.expect_download(timeout=10000) as download_info:
                    export_button.click()
                download = download_info.value
                assert download.suggested_filename.endswith(".har"), (
                    f"Unexpected HAR download filename: {download.suggested_filename!r}"
                )
                download.save_as(str(download_path))

                assert export_posts == [{"ids": [request_id]}], (
                    f"Unexpected export API requests from the UI: {export_posts!r}"
                )
                status = page.locator("#request-log-export-status").inner_text()
                assert "已导出 1 条请求" in status, f"UI did not report export success: {status!r}"
                assert not console_errors, f"Browser console errors: {console_errors!r}"
                assert not page_errors, f"Browser page errors: {page_errors!r}"
                assert not server_errors, f"Browser HTTP 5xx responses: {server_errors!r}"
            except PlaywrightError as error:
                raise AssertionError(f"Browser UI interaction failed: {error}") from error
            finally:
                browser.close()
    except PlaywrightError as error:
        raise AssertionError(f"Browser HAR export smoke failed: {error}") from error


def _check_history_har_export(base_url: str, scratch: Path) -> None:
    query = urlencode(
        [
            ("source", "browser-smoke"),
            ("token", SECRETS[2]),
            ("tag", "first"),
            ("tag", "second"),
        ]
    )
    body = {
        "event": "history-har-export-smoke",
        "api_key": SECRETS[3],
        "nested": {"password": SECRETS[4]},
    }
    status, response_body = _json_request(
        f"{base_url}/api/history-har-export?{query}",
        method="POST",
        body=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {SECRETS[0]}",
            "Cookie": f"session={SECRETS[1]}; theme=dark",
            "Content-Type": "application/json",
        },
    )
    assert status == 201, f"Mock route returned HTTP {status}"
    assert response_body == {
        "accepted": True,
        "api_key": SECRETS[7],
        "nested": {"password": SECRETS[8]},
    }, f"Unexpected mock response: {response_body!r}"

    before_status, before_snapshot = _json_request(base_url + "/_mockdock/request-log")
    assert before_status == 200, f"Request history API returned HTTP {before_status}"
    requests = before_snapshot.get("requests")
    assert isinstance(requests, list) and len(requests) == 1, (
        f"Expected exactly one history row before export, got {requests!r}"
    )
    record = requests[0]
    assert isinstance(record, dict), f"Unexpected request history row: {record!r}"
    request_id = record.get("id")
    assert isinstance(request_id, int) and request_id > 0, (
        f"History row has an invalid ID: {record!r}"
    )
    assert record.get("query") == {
        "source": ["browser-smoke"],
        "token": REDACTED_VALUE,
        "tag": ["first", "second"],
    }, f"History request query was not correctly redacted: {record.get('query')!r}"
    assert record.get("body") == {
        "event": "history-har-export-smoke",
        "api_key": REDACTED_VALUE,
        "nested": {"password": REDACTED_VALUE},
    }, f"History request body was not correctly redacted: {record.get('body')!r}"
    response_details = record.get("response_details")
    assert isinstance(response_details, dict), f"History response details are missing: {record!r}"
    assert response_details.get("body") == {
        "accepted": True,
        "api_key": REDACTED_VALUE,
        "nested": {"password": REDACTED_VALUE},
    }, f"History response body was not correctly redacted: {response_details!r}"
    assert isinstance(response_details.get("headers"), dict), (
        f"History response headers are missing: {response_details!r}"
    )
    assert "response-header-token-secret" not in json.dumps(record, ensure_ascii=False), (
        f"Sensitive response header leaked into history: {record!r}"
    )

    download_path = scratch / "request-history.har"
    _browser_export(base_url, request_id, download_path)
    assert download_path.is_file(), "Playwright did not save the downloaded HAR"
    har = json.loads(download_path.read_text(encoding="utf-8"))
    assert isinstance(har, dict), f"Downloaded HAR is not a JSON object: {har!r}"
    _check_har(har, base_url)

    after_status, after_snapshot = _json_request(base_url + "/_mockdock/request-log")
    assert after_status == 200, f"Request history API returned HTTP {after_status} after export"
    assert after_snapshot == before_snapshot, (
        "HAR export changed the complete request-history API response: "
        f"before {before_snapshot!r}, after {after_snapshot!r}"
    )


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="mockdock-history-har-export-") as temporary_directory:
        scratch = Path(temporary_directory)
        spec_path = scratch / "history-har-export-openapi.yaml"
        output_path = scratch / "server.log"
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
                _check_history_har_export(base_url, scratch)
            finally:
                _stop_server(process)
    print(
        "Request history HAR export smoke passed: real HTTP history, browser UI download, "
        "redaction, and unchanged history."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, ValueError) as error:
        print(f"Request history HAR export smoke failed: {error}", file=sys.stderr)
        raise SystemExit(1)
