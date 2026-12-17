#!/usr/bin/env python3
"""通过真实 HTTP 请求验证历史请求编辑、重放和响应对比。"""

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
from urllib.parse import urlencode
from urllib.request import Request, urlopen


STARTUP_TIMEOUT_SECONDS = 10
REDACTED_VALUE = "[已脱敏]"


def _write_spec(path: Path) -> None:
    path.write_text(
        """openapi: 3.0.3
info:
  title: Request edit replay smoke test
  version: 1.0.0
paths:
  /api/request-edit-replay/source:
    get:
      summary: Create a source request log row
      responses:
        '200':
          description: Source response
          content:
            application/json:
              schema:
                type: object
              example:
                source: true
                api_key: source-response-api-key-secret
    put:
      summary: Create a source request log row with an editable JSON body
      requestBody:
        content:
          application/json:
            schema:
              type: object
      responses:
        '200':
          description: Source response
          content:
            application/json:
              schema:
                type: object
              example:
                source: true
                api_key: source-response-api-key-secret
  /api/request-edit-replay/target:
    post:
      summary: Receive edited replay requests
      requestBody:
        content:
          application/json:
            schema:
              type: object
          text/plain:
            schema:
              type: string
      responses:
        '201':
          description: Replay target response
          content:
            application/json:
              schema:
                type: object
              example:
                accepted: true
                api_key: response-api-key-secret
  /api/request-edit-replay/error-target:
    post:
      summary: Return a client error for replay
      responses:
        '422':
          description: Replay target validation error
          content:
            application/json:
              schema:
                type: object
              example:
                error: target rejected replay
                api_key: response-error-api-key-secret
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
        details = output_path.read_bytes()
        match = startup_pattern.search(details)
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


def _request_log(base_url: str) -> list[dict[str, object]]:
    status, payload = _json_request(base_url + "/_mockdock/request-log")
    assert status == 200, f"Request log API returned HTTP {status}"
    requests = payload.get("requests")
    assert isinstance(requests, list), f"Unexpected request log response: {payload!r}"
    assert all(isinstance(row, dict) for row in requests), (
        f"Unexpected request log row: {requests!r}"
    )
    return requests


def _find_request(requests: list[dict[str, object]], identifier: object) -> dict[str, object]:
    for request in requests:
        if request.get("id") == identifier:
            return request
    raise AssertionError(f"Request log row {identifier!r} was not found")


def _header(headers: object, name: str) -> object:
    if not isinstance(headers, dict):
        raise AssertionError(f"Expected request headers object, got {headers!r}")
    return next(
        (value for key, value in headers.items() if isinstance(key, str) and key.lower() == name.lower()),
        None,
    )


def _skip_browser_check_in_ci(reason: str) -> bool:
    is_ci = os.environ.get("CI", "").lower() in {"1", "true", "yes"}
    require_browser = os.environ.get("MOCKDOCK_REQUIRE_BROWSER", "").lower() in {
        "1",
        "true",
        "yes",
    }
    if is_ci and not require_browser:
        print(f"浏览器 UI 检查跳过：{reason}", file=sys.stderr)
        return True
    return False


def _check_browser_request_edit_replay(
    base_url: str,
    source_request_id: object,
) -> int | None:
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        reason = "未安装 Python Playwright；请安装 playwright 包和 Chromium。"
        if _skip_browser_check_in_ci(reason):
            return None
        raise RuntimeError(reason) from error

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as error:
                reason = f"无法启动 Playwright Chromium：{error}"
                if _skip_browser_check_in_ci(reason):
                    return None
                raise RuntimeError(
                    f"{reason}；请安装 Playwright Chromium，脚本不会自动安装浏览器。"
                ) from error

            try:
                page = browser.new_page()
                console_errors: list[str] = []
                page_errors: list[str] = []
                server_errors: list[str] = []
                page.on(
                    "console",
                    lambda message: console_errors.append(message.text)
                    if message.type == "error"
                    else None,
                )
                page.on("pageerror", lambda error: page_errors.append(str(error)))
                page.on(
                    "response",
                    lambda response: server_errors.append(
                        f"{response.status} {response.url}"
                    )
                    if response.status >= 500
                    else None,
                )
                page.goto(base_url, wait_until="domcontentloaded")
                page.locator("#request-log-tab").click()
                record = page.locator(
                    f'#request-log-list .request-record[data-request-id="{source_request_id}"]'
                )
                record.wait_for(state="visible", timeout=10000)
                if record.get_attribute("open") is None:
                    record.locator("summary").click()

                record.locator(".request-log-edit-method").fill("POST")
                record.locator(".request-log-edit-path").fill(
                    "/api/request-edit-replay/target"
                )
                record.locator(".request-log-edit-query").fill(
                    json.dumps(
                        {
                            "origin": "browser-edited",
                            "tag": ["first", "second"],
                            "token": "browser-query-secret",
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                )
                record.locator(".request-log-edit-headers").fill(
                    json.dumps(
                        {
                            "Authorization": "Bearer browser-auth-secret",
                            "Content-Type": "application/json",
                            "X-Replay-Case": "browser-ui",
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                )
                record.locator(".request-log-edit-body_type").select_option("json")
                record.locator(".request-log-edit-body").fill(
                    json.dumps(
                        {"event": "edited-through-browser", "token": "browser-body-secret"},
                        ensure_ascii=False,
                        indent=2,
                    )
                )
                record.locator(".request-log-editor-replay").click()

                result = record.locator(".request-log-editor-result")
                replay_id_text = result.locator(".request-log-replay-id")
                replay_id_text.wait_for(state="visible", timeout=10000)
                match = re.fullmatch(r"重放请求 ID：(\d+)", replay_id_text.inner_text())
                assert match is not None, (
                    f"Browser replay result has no request id: {replay_id_text.inner_text()!r}"
                )

                comparison = result.locator(".request-log-replay-comparison")
                response_sections = comparison.locator(".request-log-response-detail")
                response_sections.first.wait_for(state="visible", timeout=10000)
                assert response_sections.count() == 2, (
                    f"Expected original and replay response sections, found "
                    f"{response_sections.count()}"
                )
                original_section = response_sections.nth(0)
                replay_section = response_sections.nth(1)
                assert original_section.locator("h3").inner_text() == "原始响应", (
                    "Browser comparison is missing the original response"
                )
                assert replay_section.locator("h3").inner_text() == "重放响应", (
                    "Browser comparison is missing the replay response"
                )
                original_response = json.loads(original_section.locator("pre").inner_text())
                replay_response = json.loads(replay_section.locator("pre").inner_text())
                assert original_response.get("status") == 200 and original_response.get("body") == {
                    "source": True,
                    "api_key": REDACTED_VALUE,
                }, f"Browser comparison has the wrong original response: {original_response!r}"
                assert replay_response.get("status") == 201 and replay_response.get("body") == {
                    "accepted": True,
                    "api_key": REDACTED_VALUE,
                }, f"Browser comparison has the wrong replay response: {replay_response!r}"
                assert not console_errors, f"Browser console errors: {console_errors!r}"
                assert not page_errors, f"Browser page errors: {page_errors!r}"
                assert not server_errors, f"Browser HTTP 5xx responses: {server_errors!r}"
                return int(match.group(1))
            except PlaywrightError as error:
                raise AssertionError(f"Browser UI interaction failed: {error}") from error
            finally:
                browser.close()
    except PlaywrightError as error:
        raise AssertionError(f"Browser UI smoke failed: {error}") from error


def _replay(
    base_url: str,
    source_request_id: object,
    edits: dict[str, object],
) -> dict[str, object]:
    status, payload = _json_request(
        f"{base_url}/_mockdock/request-log/{source_request_id}/replay",
        method="POST",
        body=json.dumps(edits, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    assert status == 200, f"Request replay returned HTTP {status}: {payload!r}"
    return payload


def _check_invalid_replay_input(base_url: str, source_request_id: object) -> None:
    status, payload = _json_request(
        f"{base_url}/_mockdock/request-log/{source_request_id}/replay",
        method="POST",
        body=json.dumps({"path": "/../_mockdock/request-log"}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    assert status == 400, f"Unsafe replay input returned HTTP {status}: {payload!r}"
    assert isinstance(payload.get("error"), str), (
        f"Invalid replay response has no error detail: {payload!r}"
    )


def _check_request_edit_replay(base_url: str) -> None:
    status, page = _request(base_url + "/")
    assert status == 200, f"Management page returned HTTP {status}"
    page_text = page.decode("utf-8")
    for marker in ("编辑请求并直接重放", "原始响应", "重放响应"):
        assert marker in page_text, f"Management page is missing {marker!r}"

    source_query = urlencode(
        [
            ("origin", "source"),
            ("tag", "first"),
            ("tag", "second"),
            ("token", "source-query-secret"),
        ]
    )
    source_status, source_body = _json_request(
        f"{base_url}/api/request-edit-replay/source?{source_query}",
        headers={"Authorization": "Bearer source-auth-secret", "X-Smoke-Source": "true"},
    )
    assert source_status == 200 and source_body == {
        "source": True,
        "api_key": "source-response-api-key-secret",
    }, (
        f"Unexpected source response: HTTP {source_status}, {source_body!r}"
    )

    initial_requests = _request_log(base_url)
    assert len(initial_requests) == 1, f"Expected one source request, got {initial_requests!r}"
    source_record = initial_requests[0]
    source_request_id = source_record.get("id")
    assert source_request_id is not None, f"Source log row has no id: {source_record!r}"
    source_response = source_record.get("response_details")
    assert isinstance(source_response, dict), (
        f"Ordinary response snapshot is missing: {source_record!r}"
    )
    assert source_response.get("status") == 200, (
        f"Ordinary response snapshot has the wrong status: {source_response!r}"
    )
    assert source_response.get("body_type") == "json" and source_response.get("body_exists") is True, (
        f"Ordinary response snapshot has the wrong body metadata: {source_response!r}"
    )
    assert isinstance(source_response.get("headers"), dict), (
        f"Ordinary response snapshot has no headers: {source_response!r}"
    )
    source_response_body = source_response.get("body")
    assert isinstance(source_response_body, dict) and source_response_body == {
        "source": True,
        "api_key": REDACTED_VALUE,
    }, f"Ordinary response body was not safely snapshotted: {source_response!r}"
    assert "source-response-api-key-secret" not in json.dumps(source_record, ensure_ascii=False), (
        f"Sensitive value leaked through ordinary response snapshot: {source_record!r}"
    )
    source_snapshot = json.loads(json.dumps(source_record, ensure_ascii=False))

    _check_invalid_replay_input(base_url, source_request_id)
    assert len(_request_log(base_url)) == 1, "Invalid replay input created a request log row"

    json_edits: dict[str, object] = {
        "method": "POST",
        "path": "/api/request-edit-replay/target",
        "query": {"origin": "edited-json", "tag": ["first", "second"], "token": "json-query-secret"},
        "headers": {
            "Authorization": "Bearer json-auth-secret",
            "Content-Type": "application/json",
            "X-Replay-Case": "json",
        },
        "body_type": "json",
        "body": {"event": "edited-json", "token": "json-body-secret"},
    }
    json_result = _replay(base_url, source_request_id, json_edits)
    assert json_result.get("source_request_id") == source_request_id, (
        f"Replay response has the wrong source id: {json_result!r}"
    )
    json_replay_id = json_result.get("replay_request_id")
    assert json_replay_id is not None and json_replay_id != source_request_id, (
        f"Replay did not create a distinct request log row: {json_result!r}"
    )
    json_response = json_result.get("response")
    assert isinstance(json_response, dict), f"Replay response envelope is missing: {json_result!r}"
    assert json_response.get("status") == 201, f"Unexpected replay status: {json_response!r}"
    assert json_response.get("body_type") == "json", f"Unexpected response type: {json_response!r}"
    assert isinstance(json_response.get("headers"), dict), f"Missing response headers: {json_response!r}"
    response_body = json_response.get("body")
    assert isinstance(response_body, dict) and response_body.get("accepted") is True, (
        f"Unexpected replay response body: {response_body!r}"
    )
    assert response_body.get("api_key") == REDACTED_VALUE, (
        f"Sensitive value was not redacted in replay response: {json_response!r}"
    )
    assert "response-api-key-secret" not in json.dumps(json_result, ensure_ascii=False), (
        f"Sensitive value leaked through replay response: {json_result!r}"
    )

    text_edits: dict[str, object] = {
        "method": "POST",
        "path": "/api/request-edit-replay/target",
        "query": {"origin": "edited-text"},
        "headers": {"Content-Type": "text/plain", "X-Replay-Case": "text"},
        "body_type": "text",
        "body": "event=edited-text\nsecret=text-body-secret",
    }
    text_result = _replay(base_url, source_request_id, text_edits)
    text_replay_id = text_result.get("replay_request_id")
    assert text_replay_id is not None and text_replay_id not in {
        source_request_id,
        json_replay_id,
    }, f"Text replay did not create a distinct request log row: {text_result!r}"

    empty_body_edits: dict[str, object] = {
        "method": "POST",
        "path": "/api/request-edit-replay/target",
        "query": {"origin": "edited-empty"},
        "headers": {"X-Replay-Case": "none"},
        "body_type": "none",
        "body": None,
    }
    empty_body_result = _replay(base_url, source_request_id, empty_body_edits)
    empty_body_replay_id = empty_body_result.get("replay_request_id")
    assert empty_body_replay_id is not None and empty_body_replay_id not in {
        source_request_id,
        json_replay_id,
        text_replay_id,
    }, f"Empty-body replay did not create a distinct request log row: {empty_body_result!r}"

    error_edits: dict[str, object] = {
        "method": "POST",
        "path": "/api/request-edit-replay/error-target",
        "headers": {"Content-Type": "application/json"},
        "body_type": "json",
        "body": {"event": "edited-error"},
    }
    error_result = _replay(base_url, source_request_id, error_edits)
    error_replay_id = error_result.get("replay_request_id")
    assert error_replay_id is not None and error_replay_id not in {
        source_request_id,
        json_replay_id,
        text_replay_id,
        empty_body_replay_id,
    }, f"Error replay did not create a distinct request log row: {error_result!r}"
    error_response = error_result.get("response")
    assert isinstance(error_response, dict), f"Error replay response envelope is missing: {error_result!r}"
    assert error_response.get("status") == 422, (
        f"Replay did not preserve the target's 422 status: {error_response!r}"
    )
    assert error_response.get("body_type") == "json", (
        f"Unexpected error response type: {error_response!r}"
    )
    error_body = error_response.get("body")
    assert isinstance(error_body, dict) and error_body.get("error") == "target rejected replay", (
        f"Replay did not preserve the target's error body: {error_response!r}"
    )
    assert error_body.get("api_key") == REDACTED_VALUE, (
        f"Sensitive value was not redacted in error response: {error_response!r}"
    )
    assert "response-error-api-key-secret" not in json.dumps(error_result, ensure_ascii=False), (
        f"Sensitive value leaked through error replay response: {error_result!r}"
    )

    requests = _request_log(base_url)
    assert len(requests) == 5, f"Expected source and four replay rows, got {requests!r}"
    unchanged_source = _find_request(requests, source_request_id)
    assert unchanged_source == source_snapshot, (
        f"Replaying changed its source record: before {source_snapshot!r}, after {unchanged_source!r}"
    )

    json_request = _find_request(requests, json_replay_id)
    json_request_response = json_request.get("response_details")
    assert isinstance(json_request_response, dict) and json_request_response.get("status") == 201, (
        f"Replay response was not saved in request history: {json_request!r}"
    )
    expected_json_fields = {
        "method": "POST",
        "path": "/api/request-edit-replay/target",
        "route": "/api/request-edit-replay/target",
        "query": {
            "origin": ["edited-json"],
            "tag": ["first", "second"],
            "token": REDACTED_VALUE,
        },
        "body": {"event": "edited-json", "token": REDACTED_VALUE},
        "status": 201,
    }
    for key, expected in expected_json_fields.items():
        actual = json_request.get(key)
        assert actual == expected, (
            f"Replayed request log {key} mismatch: expected {expected!r}, got {actual!r}"
        )
    assert _header(json_request.get("headers"), "authorization") == REDACTED_VALUE, (
        f"Authorization was not redacted in the replay log: {json_request!r}"
    )
    assert _header(json_request.get("headers"), "x-replay-case") == "json", (
        f"Edited request header was not sent: {json_request!r}"
    )

    text_request = _find_request(requests, text_replay_id)
    assert text_request.get("path") == "/api/request-edit-replay/target", (
        f"Edited text replay path was not sent: {text_request!r}"
    )
    assert text_request.get("body") == f"event=edited-text\nsecret={REDACTED_VALUE}", (
        f"Text body was not replayed and redacted as expected: {text_request!r}"
    )
    empty_body_request = _find_request(requests, empty_body_replay_id)
    assert empty_body_request.get("body") is None, (
        f"Empty request body was not preserved: {empty_body_request!r}"
    )
    assert _header(empty_body_request.get("headers"), "content-type") is None, (
        f"Empty-body replay added an implicit content type: {empty_body_request!r}"
    )
    error_request = _find_request(requests, error_replay_id)
    assert error_request.get("path") == "/api/request-edit-replay/error-target", (
        f"Edited error replay path was not sent: {error_request!r}"
    )
    assert error_request.get("status") == 422, (
        f"Target error status was not preserved in the request log: {error_request!r}"
    )

    log_text = json.dumps(requests, ensure_ascii=False)
    for secret in (
        "source-query-secret",
        "source-auth-secret",
        "json-query-secret",
        "json-auth-secret",
        "json-body-secret",
        "text-body-secret",
        "response-api-key-secret",
        "response-error-api-key-secret",
        "source-response-api-key-secret",
    ):
        assert secret not in log_text, f"Sensitive value leaked through request log API: {secret}"

    browser_replay_id = _check_browser_request_edit_replay(base_url, source_request_id)
    if browser_replay_id is not None:
        assert browser_replay_id not in {
            source_request_id,
            json_replay_id,
            text_replay_id,
            empty_body_replay_id,
            error_replay_id,
        }, f"Browser replay did not create a distinct request log row: {browser_replay_id!r}"
        browser_requests = _request_log(base_url)
        assert len(browser_requests) == 6, (
            f"Expected source and five replay rows, got {browser_requests!r}"
        )
        unchanged_source = _find_request(browser_requests, source_request_id)
        assert unchanged_source == source_snapshot, (
            f"Browser replay changed its source record: before {source_snapshot!r}, "
            f"after {unchanged_source!r}"
        )
        browser_request = _find_request(browser_requests, browser_replay_id)
        expected_browser_fields = {
            "method": "POST",
            "path": "/api/request-edit-replay/target",
            "route": "/api/request-edit-replay/target",
            "query": {
                "origin": ["browser-edited"],
                "tag": ["first", "second"],
                "token": REDACTED_VALUE,
            },
            "body": {"event": "edited-through-browser", "token": REDACTED_VALUE},
            "status": 201,
        }
        for key, expected in expected_browser_fields.items():
            assert browser_request.get(key) == expected, (
                f"Browser-edited request log {key} mismatch: expected {expected!r}, "
                f"got {browser_request.get(key)!r}"
            )
        assert _header(browser_request.get("headers"), "authorization") == REDACTED_VALUE, (
            f"Browser-edited authorization was not redacted: {browser_request!r}"
        )
        assert _header(browser_request.get("headers"), "x-replay-case") == "browser-ui", (
            f"Browser-edited request header was not sent: {browser_request!r}"
        )
        assert browser_request.get("response_details", {}).get("body") == {
            "accepted": True,
            "api_key": REDACTED_VALUE,
        }, f"Browser replay response was not safely recorded: {browser_request!r}"
        browser_log_text = json.dumps(browser_requests, ensure_ascii=False)
        for secret in (
            "browser-query-secret",
            "browser-auth-secret",
            "browser-body-secret",
            "response-api-key-secret",
        ):
            assert secret not in browser_log_text, (
                f"Sensitive value leaked through browser replay log: {secret}"
            )


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="mockdock-request-edit-replay-") as temporary_directory:
        scratch = Path(temporary_directory)
        spec_path = scratch / "request-edit-replay-openapi.yaml"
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
                _check_request_edit_replay(base_url)
            finally:
                _stop_server(process)
    print("请求历史编辑重放冒烟检查通过：真实请求、响应对比、原记录保留及脱敏均正常。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, ValueError) as error:
        print(f"请求历史编辑重放冒烟检查失败：{error}", file=sys.stderr)
        raise SystemExit(1)
