#!/usr/bin/env python3
"""Run a real-HTTP smoke check for capturing a request as a response rule."""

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
ROUTE_ID = "POST /api/request-rule-capture"
RULE_NAME = "captured-rule-smoke"
QUERY_VALUE = "capture-smoke-query"
HEADER_VALUE = "capture-smoke-header"
BODY_VALUE = "capture-smoke-body"
RESPONSE_HEADER = "X-Capture-Snapshot"
RESPONSE_HEADER_VALUE = "capture-response-header"
RESPONSE_BODY = {
    "state": "captured-response-state",
    "marker": "request-rule-capture",
}


def _write_spec(path: Path) -> None:
    path.write_text(
        """openapi: 3.0.3
info:
  title: Request rule capture smoke test
  version: 1.0.0
paths:
  /api/request-rule-capture:
    post:
      summary: Return the response captured into a request rule
      parameters:
        - name: probe
          in: query
          required: false
          schema:
            type: string
      requestBody:
        required: false
        content:
          application/json:
            schema:
              type: object
      responses:
        '202':
          description: Captured request response
          content:
            application/json:
              schema:
                type: object
      x-mockdock-scenarios:
        default: source-response
        scenarios:
          source-response:
            status: 202
            headers:
              X-Capture-Snapshot: capture-response-header
            body:
              state: captured-response-state
              marker: request-rule-capture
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


def _json_request(
    url: str,
    method: str = "GET",
    payload: object | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], dict[str, object]]:
    status, response_headers, result = _request(url, method, payload, headers)
    assert isinstance(result, dict), f"Expected a JSON object from {url}, got {result!r}"
    return status, response_headers, result


def _request_log(base_url: str) -> list[dict[str, object]]:
    status, _, payload = _json_request(base_url + "/_mockdock/request-log")
    assert status == 200, f"Request log API returned HTTP {status}: {payload!r}"
    requests = payload.get("requests")
    assert isinstance(requests, list) and all(isinstance(row, dict) for row in requests), (
        f"Unexpected request log response: {payload!r}"
    )
    return requests


def _source_record(base_url: str) -> dict[str, object]:
    requests = _request_log(base_url)
    matching_rows = [
        row
        for row in requests
        if row.get("method") == "POST" and row.get("path") == "/api/request-rule-capture"
    ]
    assert len(matching_rows) == 1, f"Expected one source request record, got {matching_rows!r}"
    source = matching_rows[0]
    assert source.get("id") is not None, f"Source request has no id: {source!r}"
    assert source.get("query", {}).get("probe") == [QUERY_VALUE], (
        f"Source query was not captured: {source!r}"
    )
    assert source.get("headers", {}).get("X-Rule-Probe") == HEADER_VALUE, (
        f"Source header was not captured: {source!r}"
    )
    assert source.get("body") == {"marker": BODY_VALUE}, (
        f"Source JSON body was not captured: {source!r}"
    )
    return source


def _response_variant(base_url: str, variant_id: str) -> dict[str, object]:
    status, _, payload = _json_request(base_url + "/_mockdock/response-variants")
    assert status == 200, f"Response variants API returned HTTP {status}: {payload!r}"
    routes = payload.get("routes")
    assert isinstance(routes, list), f"Unexpected response variants: {payload!r}"
    route = next(
        (item for item in routes if isinstance(item, dict) and item.get("id") == ROUTE_ID),
        None,
    )
    assert isinstance(route, dict), f"Captured route is missing from variants: {payload!r}"
    variants = route.get("variants")
    assert isinstance(variants, list), f"Captured route has invalid variants: {route!r}"
    variant = next(
        (
            item
            for item in variants
            if isinstance(item, dict) and item.get("id") == variant_id
        ),
        None,
    )
    assert isinstance(variant, dict), (
        f"Response variant {variant_id!r} is missing from route {ROUTE_ID!r}: {variants!r}"
    )
    return variant


def _check_capture_rule(base_url: str) -> None:
    request_url = f"{base_url}/api/request-rule-capture?probe={QUERY_VALUE}"
    request_headers = {"X-Rule-Probe": HEADER_VALUE}
    request_body = {"marker": BODY_VALUE}

    source_status, source_response_headers, source_body = _json_request(
        request_url, "POST", request_body, request_headers
    )
    assert (source_status, source_body) == (202, RESPONSE_BODY), (
        f"Unexpected source response: HTTP {source_status}, {source_body!r}"
    )
    assert source_response_headers.get(RESPONSE_HEADER) == RESPONSE_HEADER_VALUE, (
        f"Source response omitted its snapshot header: {source_response_headers!r}"
    )
    assert source_response_headers.get("X-Mockdock-Match-Source") == "default", (
        f"Source request did not use the default response: {source_response_headers!r}"
    )
    source = _source_record(base_url)
    source_id = source["id"]
    source_response = source.get("response")
    assert isinstance(source_response, dict) and isinstance(source_response.get("id"), str), (
        f"Source request did not record its selected response: {source!r}"
    )

    capture_status, _, capture_result = _json_request(
        f"{base_url}/_mockdock/request-log/{source_id}/capture-rule",
        "POST",
        {"name": RULE_NAME},
    )
    assert capture_status == 201, (
        f"Request rule capture returned HTTP {capture_status}: {capture_result!r}"
    )
    rule = capture_result.get("rule")
    assert isinstance(rule, dict), f"Capture response has no rule: {capture_result!r}"
    rule_id = rule.get("id")
    assert isinstance(rule_id, str) and rule_id, f"Captured rule has no id: {capture_result!r}"
    assert rule.get("name") == RULE_NAME, f"Captured rule has the wrong name: {rule!r}"
    captured_variant_id = rule.get("response_variant_id")
    assert isinstance(captured_variant_id, str) and captured_variant_id, (
        f"Captured rule has no response variant: {rule!r}"
    )
    assert captured_variant_id != source_response.get("id"), (
        f"Captured rule should reference a cloned response variant: {rule!r}"
    )
    returned_variant = capture_result.get("variant")
    assert isinstance(returned_variant, dict), (
        f"Capture response has no cloned variant: {capture_result!r}"
    )
    assert returned_variant.get("id") == captured_variant_id, (
        f"Capture response variant does not match its rule: {capture_result!r}"
    )
    captured_variant = _response_variant(base_url, captured_variant_id)
    assert captured_variant.get("status") == source_status, (
        f"Captured variant changed the source status: {captured_variant!r}"
    )
    captured_headers = captured_variant.get("headers")
    assert isinstance(captured_headers, dict), (
        f"Captured variant has invalid headers: {captured_variant!r}"
    )
    assert captured_headers.get(RESPONSE_HEADER) == source_response_headers.get(RESPONSE_HEADER), (
        f"Captured variant changed the source snapshot header: {captured_variant!r}"
    )
    assert captured_variant.get("body") == source_body, (
        f"Captured variant changed the source response body: {captured_variant!r}"
    )

    conditions = rule.get("conditions")
    assert isinstance(conditions, list), f"Captured rule has invalid conditions: {rule!r}"
    expected_conditions = {
        ("query", "probe", QUERY_VALUE),
        ("header", "X-Rule-Probe", HEADER_VALUE),
        ("json", "marker", BODY_VALUE),
    }
    captured_conditions = {
        (condition.get("source"), condition.get("key"), condition.get("value"))
        for condition in conditions
        if isinstance(condition, dict) and condition.get("op") == "equals"
    }
    assert expected_conditions.issubset(captured_conditions), (
        f"Captured rule omitted a source request discriminator: {conditions!r}"
    )

    response_status, response_headers, response_body = _json_request(
        request_url, "POST", request_body, request_headers
    )
    assert (response_status, response_body) == (source_status, source_body), (
        f"Captured rule returned an unexpected response: HTTP {response_status}, {response_body!r}"
    )
    assert response_headers.get(RESPONSE_HEADER) == source_response_headers.get(RESPONSE_HEADER), (
        f"Captured rule changed the source response header: {response_headers!r}"
    )
    assert response_headers.get("X-Mockdock-Match-Source") == "rule", (
        f"Repeated request did not match a request rule: {response_headers!r}"
    )
    assert response_headers.get("X-Mockdock-Matched-Rule-Id") == rule_id, (
        f"Repeated request reported the wrong matched rule: {response_headers!r}"
    )

    matching_rows = [
        row
        for row in _request_log(base_url)
        if row.get("method") == "POST" and row.get("path") == "/api/request-rule-capture"
    ]
    assert len(matching_rows) == 2, f"Expected source and matched requests, got {matching_rows!r}"
    matched = next((row for row in matching_rows if row.get("id") != source_id), None)
    assert matched is not None, f"Matched request record was not found: {matching_rows!r}"
    assert matched.get("matched_rule", {}).get("id") == rule_id, (
        f"Request log did not record the captured rule match: {matched!r}"
    )
    assert matched.get("response", {}).get("id") == captured_variant_id, (
        f"Request log did not record the cloned response variant: {matched!r}"
    )


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="mockdock-request-rule-capture-") as directory:
        scratch = Path(directory)
        spec_path = scratch / "request-rule-capture-openapi.yaml"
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
                _check_capture_rule(base_url)
            finally:
                _stop_server(process)
    print("Request rule capture smoke passed: source history, captured rule, matched HTTP response and log.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, ValueError) as error:
        print(f"Request rule capture smoke failed: {error}", file=sys.stderr)
        raise SystemExit(1)
