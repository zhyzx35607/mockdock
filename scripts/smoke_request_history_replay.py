#!/usr/bin/env python3
"""Run a real-HTTP smoke check for request history visibility and replay."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlencode

from smoke_request_replay_edit import (
    REDACTED_VALUE,
    _header,
    _find_request,
    _request,
    _request_log,
    _stop_server,
    _wait_for_server,
    _write_spec,
)


def _check_management_page(base_url: str) -> None:
    status, response = _request(base_url + "/")
    page = response.decode("utf-8")
    assert status == 200, f"Management page returned HTTP {status}"
    for marker in (
        'id="request-log-tab"',
        'id="request-log-page"',
        'id="request-log-list"',
        'id="request-log-status-filter"',
        "查询参数",
        "request.query",
        'id="clear-request-log"',
    ):
        assert marker in page, f"Request history page is missing {marker!r}"


def _check_query_visibility(base_url: str) -> dict[str, object]:
    requests = _request_log(base_url)
    source_request = next(
        (
            request
            for request in requests
            if request.get("path") == "/api/request-edit-replay/source"
        ),
        None,
    )
    assert isinstance(source_request, dict), (
        f"Source request is missing from request history: {requests!r}"
    )
    assert source_request.get("query") == {
        "origin": ["source"],
        "tag": ["first", "second"],
        "token": REDACTED_VALUE,
    }, f"Request history did not expose the source query: {source_request!r}"
    return source_request


def _check_browser_history_replay(base_url: str, source_record: dict[str, object]) -> int:
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "浏览器端到端验证需要 Python Playwright 和已安装的 Chromium。"
        ) from error

    source_request_id = source_record["id"]
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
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

                method = record.locator(".request-log-edit-method")
                path = record.locator(".request-log-edit-path")
                query = record.locator(".request-log-edit-query")
                headers = record.locator(".request-log-edit-headers")
                body_type = record.locator(".request-log-edit-body_type")
                body = record.locator(".request-log-edit-body")
                assert method.input_value() == "PUT", (
                    f"History method was not loaded into the editor: {method.input_value()!r}"
                )
                assert path.input_value() == "/api/request-edit-replay/source", (
                    f"History path was not loaded into the editor: {path.input_value()!r}"
                )
                loaded_query = json.loads(query.input_value())
                assert loaded_query == source_record["query"], (
                    f"History query was not loaded into the editor: {loaded_query!r}"
                )
                loaded_headers = json.loads(headers.input_value())
                assert body_type.input_value() == "json", (
                    f"History body type was not loaded into the editor: {body_type.input_value()!r}"
                )
                assert _header(loaded_headers, "X-Smoke-Case") == "history-source", (
                    f"History headers were not loaded into the editor: {loaded_headers!r}"
                )
                assert _header(loaded_headers, "Authorization") == REDACTED_VALUE, (
                    f"Sensitive history headers were not safely loaded: {loaded_headers!r}"
                )
                assert json.loads(body.input_value()) == {
                    "event": "history-source",
                    "api_key": REDACTED_VALUE,
                }, f"History body was not loaded safely into the editor: {body.input_value()!r}"

                method.fill("POST")
                path.fill("/api/request-edit-replay/target")
                query.fill(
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
                headers.fill(
                    json.dumps(
                        {
                            "Authorization": "Bearer browser-auth-secret",
                            "Content-Type": "application/json",
                            "X-Smoke-Case": "history-replay-browser",
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                )
                body_type.select_option("json")
                body.fill(
                    json.dumps(
                        {
                            "event": "edited-through-browser",
                            "api_key": "browser-body-secret",
                        },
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
                replay_request_id = int(match.group(1))
                assert replay_request_id != source_request_id, (
                    f"Replay reused the source request id {source_request_id!r}"
                )

                response_sections = result.locator(
                    ".request-log-replay-comparison .request-log-response-detail"
                )
                response_sections.first.wait_for(state="visible", timeout=10000)
                assert response_sections.count() == 2, (
                    f"Expected original and replay responses, found {response_sections.count()}"
                )
                original_section = response_sections.nth(0)
                replay_section = response_sections.nth(1)
                assert original_section.locator("h3").inner_text() == "原始响应"
                assert replay_section.locator("h3").inner_text() == "重放响应"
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

                new_record = page.locator(
                    f'#request-log-list .request-record[data-request-id="{replay_request_id}"]'
                )
                new_record.wait_for(state="visible", timeout=10000)
                assert not console_errors, f"Browser console errors: {console_errors!r}"
                assert not page_errors, f"Browser page errors: {page_errors!r}"
                assert not server_errors, f"Browser HTTP 5xx responses: {server_errors!r}"
                return replay_request_id
            finally:
                browser.close()
    except PlaywrightError as error:
        raise AssertionError(f"Browser history replay failed: {error}") from error


def _check_history_replay(base_url: str) -> None:
    source_query = urlencode(
        [
            ("origin", "source"),
            ("tag", "first"),
            ("tag", "second"),
            ("token", "source-query-secret"),
        ]
    )
    source_status, source_body = _request(
        f"{base_url}/api/request-edit-replay/source?{source_query}",
        method="PUT",
        body=json.dumps(
            {"event": "history-source", "api_key": "source-body-secret"}
        ).encode("utf-8"),
        headers={
            "Authorization": "Bearer source-auth-secret",
            "Content-Type": "application/json",
            "X-Smoke-Case": "history-source",
        },
    )
    assert source_status == 200, f"Source route returned HTTP {source_status}"
    assert json.loads(source_body.decode("utf-8")) == {
        "source": True,
        "api_key": "source-response-api-key-secret",
    }, (
        f"Unexpected source response: {source_body!r}"
    )

    _check_management_page(base_url)
    source_record = _check_query_visibility(base_url)
    source_request_id = source_record.get("id")
    assert source_request_id is not None, f"Source history row has no id: {source_record!r}"
    source_snapshot = json.loads(json.dumps(source_record, ensure_ascii=False))
    source_response = source_record.get("response_details")
    assert isinstance(source_response, dict), (
        f"Source response is missing from request history: {source_record!r}"
    )
    assert source_response.get("status") == 200, (
        f"Source response status is incorrect: {source_response!r}"
    )
    assert source_response.get("body_type") == "json" and source_response.get("body_exists") is True, (
        f"Source response metadata is incorrect: {source_response!r}"
    )
    assert source_response.get("body") == {
        "source": True,
        "api_key": REDACTED_VALUE,
    }, f"Source response was not safely snapshotted: {source_response!r}"

    assert source_record.get("method") == "PUT", (
        f"Unexpected source request method: {source_record!r}"
    )
    assert source_record.get("body") == {
        "event": "history-source",
        "api_key": REDACTED_VALUE,
    }, f"Source request body was not safely snapshotted: {source_record!r}"
    replay_request_id = _check_browser_history_replay(base_url, source_record)

    requests = _request_log(base_url)
    assert len(requests) == 2, f"Expected source and replay history rows, got {requests!r}"
    unchanged_source = _find_request(requests, source_request_id)
    assert unchanged_source == source_snapshot, (
        "Replay changed the source history row: "
        f"before {source_snapshot!r}, after {unchanged_source!r}"
    )

    replay_request = _find_request(requests, replay_request_id)
    replay_response = replay_request.get("response_details")
    assert isinstance(replay_response, dict) and replay_response.get("status") == 201, (
        f"Replay response was not saved in request history: {replay_request!r}"
    )
    assert replay_response.get("body") == {
        "accepted": True,
        "api_key": REDACTED_VALUE,
    }, f"Saved replay response differs from the browser result: {replay_response!r}"
    expected_replay_fields = {
        "method": "POST",
        "path": "/api/request-edit-replay/target",
        "route": "/api/request-edit-replay/target",
        "query": {
            "origin": ["browser-edited"],
            "tag": ["first", "second"],
            "token": REDACTED_VALUE,
        },
        "body": {"event": "edited-through-browser", "api_key": REDACTED_VALUE},
        "status": 201,
    }
    for key, expected in expected_replay_fields.items():
        assert replay_request.get(key) == expected, (
            f"Replayed history {key} mismatch: expected {expected!r}, "
            f"got {replay_request.get(key)!r}"
        )
    headers = replay_request.get("headers")
    assert isinstance(headers, dict), f"Replay request headers are missing: {replay_request!r}"
    assert next(
        (value for name, value in headers.items() if name.lower() == "authorization"), None
    ) == REDACTED_VALUE, f"Replay authorization was not redacted: {replay_request!r}"

    serialized = json.dumps({"requests": requests}, ensure_ascii=False)
    for secret in (
        "source-query-secret",
        "source-auth-secret",
        "browser-query-secret",
        "browser-auth-secret",
        "browser-body-secret",
        "source-body-secret",
        "response-api-key-secret",
        "source-response-api-key-secret",
    ):
        assert secret not in serialized, f"Sensitive value leaked through history replay: {secret}"


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(
        prefix="mockdock-request-history-replay-"
    ) as temporary_directory:
        scratch = Path(temporary_directory)
        spec_path = scratch / "request-history-replay-openapi.yaml"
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
                _check_history_replay(base_url)
            finally:
                _stop_server(process)
    print(
        "Request history replay smoke passed: real browser editor and replay, "
        "response comparison, new history row, and source preservation."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, ValueError) as error:
        print(f"Request history replay smoke failed: {error}", file=sys.stderr)
        raise SystemExit(1)
