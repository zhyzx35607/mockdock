#!/usr/bin/env python3
"""Run a real-HTTP smoke check for Mockdock request history."""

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
from urllib.request import Request, urlopen


STARTUP_TIMEOUT_SECONDS = 10


def _write_spec(path: Path) -> None:
    path.write_text(
        """openapi: 3.0.3
info:
  title: Request history smoke test
  version: 1.0.0
paths:
  /api/request-history:
    post:
      summary: Record a request for the smoke test
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
            example:
              event: request-history-smoke
      responses:
        '202':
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
    startup_pattern = re.compile(rb"127\.0\.0\.1:(\d+)/")
    while time.monotonic() < deadline:
        if process.poll() is not None:
            details = output_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"Mockdock exited before startup:\n{details}")
        details = output_path.read_bytes()
        match = startup_pattern.search(details)
        if match:
            port = int(match.group(1))
            return f"http://127.0.0.1:{port}"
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


def _check_request_history(base_url: str) -> None:
    ui_status, ui_body = _request(base_url + "/")
    ui = ui_body.decode("utf-8")
    assert ui_status == 200, f"Management page returned HTTP {ui_status}"
    for marker in (
        'id="request-log-tab"',
        'id="request-log-page"',
        'id="request-log-list"',
        'id="request-log-status-filter"',
        'id="clear-request-log"',
        "请求日志",
        "请求体",
        "响应状态",
    ):
        assert marker in ui, f"Request history UI is missing {marker!r}"

    query = "source=script-smoke&tag=first&tag=second"
    request_body = {"event": "request-history-smoke", "count": 3}
    request_status, response_body = _json_request(
        f"{base_url}/api/request-history?{query}",
        method="POST",
        body=json.dumps(request_body).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Smoke-Case": "request-history"},
    )
    assert request_status == 202, f"Mock route returned HTTP {request_status}"
    assert response_body == {"accepted": True}, f"Unexpected mock response: {response_body!r}"

    api_status, log_payload = _json_request(base_url + "/_mockdock/request-log")
    assert api_status == 200, f"Request log API returned HTTP {api_status}"
    requests = log_payload.get("requests")
    assert isinstance(requests, list) and len(requests) == 1, (
        f"Expected one logged mock request, got {requests!r}"
    )
    record = requests[0]
    assert isinstance(record, dict), f"Unexpected request log row: {record!r}"
    expected_values = {
        "method": "POST",
        "path": "/api/request-history",
        "route": "/api/request-history",
        "query": {"source": ["script-smoke"], "tag": ["first", "second"]},
        "body": request_body,
        "status": 202,
    }
    for key, expected in expected_values.items():
        actual = record.get(key)
        assert actual == expected, f"Request log {key} mismatch: expected {expected!r}, got {actual!r}"

    clear_status, clear_payload = _json_request(
        base_url + "/_mockdock/request-log", method="DELETE"
    )
    assert clear_status == 200 and clear_payload == {"cleared": True}, (
        f"Could not clear request history: HTTP {clear_status}, {clear_payload!r}"
    )
    empty_status, empty_payload = _json_request(base_url + "/_mockdock/request-log")
    assert empty_status == 200 and empty_payload == {"requests": []}, (
        f"Request history is not empty after clearing: {empty_payload!r}"
    )


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="mockdock-request-history-") as temporary_directory:
        scratch = Path(temporary_directory)
        spec_path = scratch / "request-history-openapi.yaml"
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
                _check_request_history(base_url)
            finally:
                _stop_server(process)
    print("Request history smoke passed: UI, real HTTP logging, and clear API.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, ValueError) as error:
        print(f"Request history smoke failed: {error}", file=sys.stderr)
        raise SystemExit(1)
