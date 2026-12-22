#!/usr/bin/env python3
"""Run a real-HTTP smoke check for Mockdock request history and replay."""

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
    _find_request,
    _header,
    _json_request,
    _request,
    _request_log,
    _stop_server,
    _wait_for_server,
)


def _write_spec(path: Path) -> None:
    path.write_text(
        """openapi: 3.0.3
info:
  title: Request history replay smoke test
  version: 1.0.0
paths:
  /api/request-history-replay/source:
    put:
      summary: Return a stable response for request history replay
      requestBody:
        content:
          application/json:
            schema:
              type: object
      responses:
        '200':
          description: Stable source and replay response
          content:
            application/json:
              schema:
                type: object
              example:
                replayed: true
                result: unchanged
""",
        encoding="utf-8",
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
        "无需编辑，直接重放",
        'id="clear-request-log"',
    ):
        assert marker in page, f"Request history page is missing {marker!r}"


def _route_configuration_snapshot(base_url: str, spec_path: Path) -> dict[str, object]:
    status, response = _json_request(base_url + "/_mockdock/response-variants")
    assert status == 200, f"Response variant API returned HTTP {status}"
    return {"response_variants": response, "spec": spec_path.read_bytes()}


def _check_browser_history_replay(
    base_url: str,
    source_record: dict[str, object],
) -> int:
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "Browser end-to-end verification needs Python Playwright and Chromium."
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
                assert method.input_value() == source_record["method"], (
                    f"History method was not loaded into the editor: {method.input_value()!r}"
                )
                assert path.input_value() == source_record["path"], (
                    f"History path was not loaded into the editor: {path.input_value()!r}"
                )
                assert json.loads(query.input_value()) == source_record["query"], (
                    f"History query was not loaded into the editor: {query.input_value()!r}"
                )
                loaded_headers = json.loads(headers.input_value())
                assert _header(loaded_headers, "X-Smoke-Case") == "unchanged-replay", (
                    f"History headers were not loaded into the editor: {loaded_headers!r}"
                )
                assert body_type.input_value() == "json", (
                    f"History body type was not loaded into the editor: {body_type.input_value()!r}"
                )
                assert json.loads(body.input_value()) == source_record["body"], (
                    f"History body was not loaded into the editor: {body.input_value()!r}"
                )

                record.locator(
                    ".request-log-direct-replay .request-log-direct-replay-button"
                ).click()

                direct_result = record.locator(".request-log-direct-replay-result")
                replay_id_text = direct_result.locator(".request-log-replay-id")
                replay_id_text.wait_for(state="visible", timeout=10000)
                match = re.fullmatch(r"重放请求 ID：(\d+)", replay_id_text.inner_text())
                assert match is not None, (
                    f"Direct replay result has no request id: {replay_id_text.inner_text()!r}"
                )
                replay_request_id = int(match.group(1))
                assert replay_request_id != source_request_id, (
                    f"Replay reused the source request id {source_request_id!r}"
                )

                status = record.locator(
                    ".request-log-direct-replay .request-log-editor-status"
                )
                status.wait_for(state="visible", timeout=10000)
                assert status.inner_text() == "直接重放完成 · HTTP 200", (
                    f"Direct replay reported an unexpected result: {status.inner_text()!r}"
                )
                response_section = direct_result.locator(
                    ".request-log-response-detail"
                )
                response_section.wait_for(state="visible", timeout=10000)
                assert response_section.locator("h3").inner_text() == "直接重放响应"
                replay_response = json.loads(response_section.locator("pre").inner_text())
                assert replay_response.get("status") == 200 and replay_response.get(
                    "body"
                ) == {"replayed": True, "result": "unchanged"}, (
                    f"Browser replay showed the wrong response: {replay_response!r}"
                )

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


def _check_history_replay(base_url: str, spec_path: Path) -> None:
    source_query = urlencode(
        [
            ("origin", "source"),
            ("tag", "first"),
            ("tag", "second"),
        ]
    )
    source_path = "/api/request-history-replay/source"
    source_body = {"event": "history-source", "count": 2}
    expected_response = {"replayed": True, "result": "unchanged"}
    source_status, source_response = _request(
        f"{base_url}{source_path}?{source_query}",
        method="PUT",
        body=json.dumps(source_body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "X-Smoke-Case": "unchanged-replay",
        },
    )
    assert source_status == 200, f"Source route returned HTTP {source_status}"
    assert json.loads(source_response.decode("utf-8")) == expected_response, (
        f"Unexpected source response: {source_response!r}"
    )

    _check_management_page(base_url)
    requests = _request_log(base_url)
    assert len(requests) == 1, f"Expected one source history row, got {requests!r}"
    source_record = requests[0]
    source_request_id = source_record.get("id")
    assert source_request_id is not None, f"Source history row has no id: {source_record!r}"
    assert source_record.get("method") == "PUT", f"Unexpected source request: {source_record!r}"
    assert source_record.get("path") == source_path, f"Unexpected source request: {source_record!r}"
    assert source_record.get("route") == source_path, f"Unexpected source route: {source_record!r}"
    expected_query = {"origin": ["source"], "tag": ["first", "second"]}
    assert source_record.get("query") == expected_query, (
        f"Source query was not preserved in history: {source_record!r}"
    )
    assert source_record.get("body") == source_body, (
        f"Source body was not preserved in history: {source_record!r}"
    )
    assert _header(source_record.get("headers"), "X-Smoke-Case") == "unchanged-replay", (
        f"Source custom header was not preserved in history: {source_record!r}"
    )
    source_response_details = source_record.get("response_details")
    assert isinstance(source_response_details, dict), (
        f"Source response is missing from request history: {source_record!r}"
    )
    assert source_response_details.get("status") == 200 and source_response_details.get(
        "body"
    ) == expected_response, f"Unexpected source response snapshot: {source_response_details!r}"

    source_snapshot = json.loads(json.dumps(source_record, ensure_ascii=False))
    route_configuration_before = _route_configuration_snapshot(base_url, spec_path)
    replay_request_id = _check_browser_history_replay(base_url, source_record)

    replayed_requests = _request_log(base_url)
    assert len(replayed_requests) == 2, (
        f"Expected source and replay history rows, got {replayed_requests!r}"
    )
    unchanged_source = _find_request(replayed_requests, source_request_id)
    assert unchanged_source == source_snapshot, (
        "Replay changed the source history row: "
        f"before {source_snapshot!r}, after {unchanged_source!r}"
    )
    replay_request = _find_request(replayed_requests, replay_request_id)
    expected_replay_fields = {
        "method": "PUT",
        "path": source_path,
        "route": source_path,
        "query": expected_query,
        "body": source_body,
        "status": 200,
    }
    for key, expected in expected_replay_fields.items():
        assert replay_request.get(key) == expected, (
            f"Replayed history {key} mismatch: expected {expected!r}, "
            f"got {replay_request.get(key)!r}"
        )
    assert _header(replay_request.get("headers"), "X-Smoke-Case") == "unchanged-replay", (
        f"Replayed custom header was not preserved: {replay_request!r}"
    )
    replay_response = replay_request.get("response_details")
    assert isinstance(replay_response, dict) and replay_response.get("status") == 200, (
        f"Replay response was not saved in request history: {replay_request!r}"
    )
    assert replay_response.get("body") == expected_response, (
        f"Saved replay response differs from the source response: {replay_request!r}"
    )

    route_configuration_after = _route_configuration_snapshot(base_url, spec_path)
    assert route_configuration_after == route_configuration_before, (
        "Replay changed the route configuration: "
        f"before {route_configuration_before!r}, after {route_configuration_after!r}"
    )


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
                _check_history_replay(base_url, spec_path)
            finally:
                _stop_server(process)
    print(
        "Request history replay smoke passed: unchanged browser replay, "
        "request history preservation, and route configuration stability."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, ValueError) as error:
        print(f"Request history replay smoke failed: {error}", file=sys.stderr)
        raise SystemExit(1)
