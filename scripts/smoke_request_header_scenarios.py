#!/usr/bin/env python3
"""Run a real-HTTP smoke check for request-header response rules."""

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
  title: Request header scenarios smoke test
  version: 1.0.0
paths:
  /api/header-scenarios:
    get:
      summary: Select a response by request header
      responses:
        '200':
          description: Default response when no header rule matches
          content:
            application/json:
              schema:
                type: object
              example:
                state: default
                message: No request-header rule matched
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


def _request_json(
    url: str,
    method: str = "GET",
    payload: object | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, object, object]:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request_headers = dict(headers or {})
    if body is not None:
        request_headers.setdefault("Content-Type", "application/json")
    request = Request(url, data=body, headers=request_headers, method=method)
    try:
        response = urlopen(request, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        decoded = json.loads(raw.decode("utf-8")) if raw else None
        return response.status, response.headers, decoded


def _check_request_header_scenarios(base_url: str) -> None:
    route_id = "GET /api/header-scenarios"
    variants_url = base_url + "/_mockdock/response-variants"
    rules_url = base_url + "/_mockdock/request-response-rules"

    matched_body = {"state": "matched", "tier": "gold"}
    status, _, result = _request_json(
        variants_url,
        "POST",
        {
            "route_id": route_id,
            "variant": {
                "id": "header-match",
                "name": "Gold header response",
                "status": 202,
                "headers": {"X-Scenario": "header-match"},
                "body": matched_body,
            },
        },
    )
    assert status == 201, f"Could not create response variant: HTTP {status}, {result!r}"

    rules = [
        {
            "id": "gold-plan",
            "name": "Gold plan header",
            "enabled": True,
            "response_variant_id": "header-match",
            "conditions": [
                {
                    "source": "header",
                    "key": "X-Plan",
                    "op": "equals",
                    "value": "gold",
                }
            ],
        }
    ]
    status, _, result = _request_json(
        rules_url,
        "PUT",
        {"route_id": route_id, "rules": rules, "default_response_id": "default"},
    )
    assert status == 200, f"Could not save request-header rule: HTTP {status}, {result!r}"

    response_status, response_headers, response_body = _request_json(
        base_url + "/api/header-scenarios", headers={"X-Plan": "gold"}
    )
    assert (response_status, response_body) == (202, matched_body), (
        f"Matching header returned HTTP {response_status} and {response_body!r}"
    )
    assert response_headers.get("X-Scenario") == "header-match", (
        f"Matching response header is incorrect: {response_headers.get('X-Scenario')!r}"
    )
    assert response_headers.get("X-Mockdock-Match-Source") == "rule", (
        "Matching request did not report rule as its match source"
    )
    assert response_headers.get("X-Mockdock-Matched-Rule-Id") == "gold-plan", (
        "Matching request reported the wrong rule ID"
    )

    default_body = {
        "state": "default",
        "message": "No request-header rule matched",
    }
    response_status, response_headers, response_body = _request_json(
        base_url + "/api/header-scenarios", headers={"X-Plan": "silver"}
    )
    assert (response_status, response_body) == (200, default_body), (
        f"Unmatched header did not return the default response: "
        f"HTTP {response_status}, {response_body!r}"
    )
    assert response_headers.get("X-Mockdock-Match-Source") == "default", (
        "Unmatched request did not report default as its match source"
    )
    assert response_headers.get("X-Mockdock-Matched-Rule-Id") is None, (
        "Unmatched request unexpectedly reported a matched rule ID"
    )

    log_status, _, log_payload = _request_json(base_url + "/_mockdock/request-log")
    assert log_status == 200, f"Request log API returned HTTP {log_status}"
    assert isinstance(log_payload, dict), f"Unexpected request log payload: {log_payload!r}"
    requests = log_payload.get("requests")
    assert isinstance(requests, list) and len(requests) == 2, (
        f"Expected two logged scenario requests, got {requests!r}"
    )
    records_by_status = {
        record.get("status"): record
        for record in requests
        if isinstance(record, dict)
    }
    matched_record = records_by_status.get(202)
    assert isinstance(matched_record, dict), f"Matching request missing from log: {requests!r}"
    assert matched_record.get("path") == "/api/header-scenarios", (
        f"Matching request log path is incorrect: {matched_record!r}"
    )
    assert matched_record.get("matched_rule", {}).get("id") == "gold-plan", (
        f"Matching request log did not record the rule outcome: {matched_record!r}"
    )
    assert matched_record.get("response", {}).get("id") == "header-match", (
        f"Matching request log did not record the selected response: {matched_record!r}"
    )

    unmatched_record = records_by_status.get(200)
    assert isinstance(unmatched_record, dict), f"Unmatched request missing from log: {requests!r}"
    assert unmatched_record.get("path") == "/api/header-scenarios", (
        f"Unmatched request log path is incorrect: {unmatched_record!r}"
    )
    assert unmatched_record.get("matched_rule") is None, (
        f"Unmatched request log unexpectedly records a rule: {unmatched_record!r}"
    )
    assert unmatched_record.get("response", {}).get("id") == "default", (
        f"Unmatched request log did not record the default response: {unmatched_record!r}"
    )


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="mockdock-request-header-scenarios-") as directory:
        scratch = Path(directory)
        spec_path = scratch / "request-header-scenarios-openapi.yaml"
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
                _check_request_header_scenarios(base_url)
            finally:
                _stop_server(process)
    print("Request header scenarios smoke passed: matched and default responses plus request log.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, ValueError) as error:
        print(f"Request header scenarios smoke failed: {error}", file=sys.stderr)
        raise SystemExit(1)
