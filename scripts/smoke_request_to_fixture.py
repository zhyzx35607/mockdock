#!/usr/bin/env python3
"""Verify request-to-fixture creation against a real Mockdock CLI process."""

from __future__ import annotations

import json
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
STARTUP_TIMEOUT_SECONDS = 10

SPEC = """\
openapi: 3.0.3
info:
  title: Request to fixture smoke check
  version: 1.0.0
paths:
  /catalog/search:
    get:
      parameters:
        - name: term
          in: query
          schema:
            type: string
        - name: access_token
          in: query
          schema:
            type: string
      responses:
        '200':
          description: Default search result
          content:
            application/json:
              example:
                items: []
  /catalog/featured:
    get:
      responses:
        '200':
          description: Default featured result
          content:
            application/json:
              example:
                items: []
"""


def http_json(
    url: str,
    method: str = "GET",
    payload: object | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], object]:
    data = (
        None
        if payload is None
        else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    )
    request_headers = dict(headers or {})
    if data is not None:
        request_headers["Content-Type"] = "application/json"
    request = Request(url, data=data, method=method, headers=request_headers)
    try:
        response = urlopen(request, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        response_headers = {
            name.lower(): value for name, value in response.headers.items()
        }
        raw_body = response.read()
        body = json.loads(raw_body.decode("utf-8")) if raw_body else None
        return response.status, response_headers, body


def expect_response(
    response: tuple[int, dict[str, str], object],
    expected_status: int,
    expected_body: object,
    *,
    source: str | None = None,
    rule_id: str | None = None,
    context: str,
) -> None:
    status, headers, body = response
    if status != expected_status or body != expected_body:
        raise AssertionError(f"{context}: HTTP {status}, body={body!r}")
    if source is not None and headers.get("x-mockdock-match-source") != source:
        raise AssertionError(f"{context}: unexpected match source {headers!r}")
    if rule_id is not None and headers.get("x-mockdock-matched-rule-id") != rule_id:
        raise AssertionError(f"{context}: unexpected matched rule {headers!r}")


def wait_for_startup(process: subprocess.Popen[str]) -> str:
    output: queue.Queue[str] = queue.Queue()
    output_lines: list[str] = []

    def read_output() -> None:
        assert process.stdout is not None
        for line in process.stdout:
            output_lines.append(line)
            output.put(line)

    threading.Thread(target=read_output, daemon=True).start()
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        try:
            line = output.get(timeout=min(0.1, deadline - time.monotonic()))
        except queue.Empty:
            if process.poll() is not None:
                break
            continue
        match = re.search(r"Mockdock 已启动：http://127\.0\.0\.1:(\d+)/", line)
        if match:
            return f"http://127.0.0.1:{match.group(1)}"
    process_output = "".join(output_lines)
    raise RuntimeError(
        f"Mockdock did not print its startup URL within {STARTUP_TIMEOUT_SECONDS} "
        f"seconds. Output received: {process_output}"
    )


def stop_server(process: subprocess.Popen[str]) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)


def request_log_entries(base_url: str) -> list[dict[str, object]]:
    status, _, payload = http_json(f"{base_url}/_mockdock/request-log")
    if status != 200 or not isinstance(payload, dict):
        raise AssertionError(f"Unexpected request log response: {payload!r}")
    requests = payload.get("requests")
    if not isinstance(requests, list):
        raise AssertionError(f"Request log omitted its request list: {payload!r}")
    return requests


def create_fixture(
    base_url: str,
    request_id: int,
    name: str,
    response_status: int,
    response_body: object,
    conditions: list[dict[str, str]],
) -> dict[str, object]:
    status, _, result = http_json(
        f"{base_url}/_mockdock/request-to-fixture",
        "POST",
        {
            "request_id": request_id,
            "name": name,
            "status": response_status,
            "response_body": response_body,
            "content_type": "application/json",
            "conditions": conditions,
        },
    )
    if status != 201 or not isinstance(result, dict):
        raise AssertionError(f"Fixture creation returned HTTP {status}: {result!r}")
    return result


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="mockdock-request-fixture-") as directory:
        spec_path = Path(directory) / "openapi.yaml"
        spec_path.write_text(SPEC, encoding="utf-8")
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
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            base_url = wait_for_startup(process)
            route_path = "/catalog/search"
            route_id = f"GET {route_path}"
            default_body = {"items": []}
            secret = "request-to-fixture-smoke-secret-71f4"
            query = {"term": "bluebird", "access_token": secret}
            request_url = f"{base_url}{route_path}?{urlencode(query)}"

            expect_response(
                http_json(request_url),
                200,
                default_body,
                source="default",
                context="Initial request",
            )

            recorded = next(
                (
                    item
                    for item in request_log_entries(base_url)
                    if item.get("method") == "GET"
                    and item.get("path") == route_path
                    and item.get("query", {}).get("term") == ["bluebird"]
                ),
                None,
            )
            if recorded is None:
                raise AssertionError(
                    "Initial request was not present in the request log"
                )
            fixture_conditions = recorded.get("fixture_conditions")
            expected_conditions = [
                {
                    "source": "query",
                    "key": "term",
                    "op": "equals",
                    "value": "bluebird",
                }
            ]
            if (
                recorded.get("query", {}).get("access_token") != "[已脱敏]"
                or secret in json.dumps(recorded, ensure_ascii=False)
                or recorded.get("fixture_supported") is not True
                or fixture_conditions != expected_conditions
            ):
                raise AssertionError(
                    f"Request log did not safely record fixture data: {recorded!r}"
                )

            conditions = [
                {"source": "query", "key": "term", "op": "equals", "value": "bluebird"},
                {
                    "source": "header",
                    "key": "X-Fixture-Mode",
                    "op": "equals",
                    "value": "manual",
                },
            ]
            fixture_body = {
                "fixture": "request-to-fixture-smoke-response",
                "items": [{"id": "book-17", "title": "Bluebird"}],
            }
            create_fixture(
                base_url,
                recorded["id"],
                "Request fixture smoke check",
                202,
                fixture_body,
                conditions,
            )

            status, _, routes_payload = http_json(
                f"{base_url}/_mockdock/request-response-rules"
            )
            if status != 200 or not isinstance(routes_payload, dict):
                raise AssertionError(
                    f"Unexpected saved routes response: {routes_payload!r}"
                )
            route = next(
                (
                    item
                    for item in routes_payload.get("routes", [])
                    if item.get("id") == route_id
                ),
                None,
            )
            variant = next(
                (
                    item
                    for item in (route or {}).get("variants", [])
                    if item.get("name") == "Request fixture smoke check"
                ),
                None,
            )
            rule = next(
                (
                    item
                    for item in (route or {}).get("rules", [])
                    if variant is not None
                    and item.get("response_variant_id") == variant.get("id")
                ),
                None,
            )
            if (
                variant is None
                or variant.get("status") != 202
                or variant.get("body") != fixture_body
                or variant.get("body_type") != "json"
                or rule is None
                or rule.get("conditions") != conditions
            ):
                raise AssertionError(
                    f"Fixture response or request rule was not saved correctly: variant={variant!r}, rule={rule!r}"
                )
            saved_rule = json.dumps(rule, ensure_ascii=False)
            if secret in saved_rule or "[已脱敏]" in saved_rule:
                raise AssertionError("Saved rule contains sensitive request data")

            response = http_json(request_url, headers={"X-Fixture-Mode": "manual"})
            expect_response(
                response,
                202,
                fixture_body,
                source="rule",
                rule_id=rule["id"],
                context="Matching request",
            )
            if (
                response[1].get("content-type", "").split(";", 1)[0]
                != "application/json"
            ):
                raise AssertionError(
                    "Matching response did not identify the saved rule"
                )

            unmatched_url = (
                f"{base_url}{route_path}?{urlencode({**query, 'term': 'robin'})}"
            )
            response = http_json(unmatched_url)
            expect_response(
                response,
                200,
                default_body,
                source="default",
                context="Unmatched request",
            )
            if response[1].get("x-mockdock-matched-rule-id") is not None:
                raise AssertionError("Unmatched request returned a matched rule ID")

            featured_path = "/catalog/featured"
            expect_response(
                http_json(f"{base_url}{featured_path}"),
                200,
                default_body,
                source="default",
                context="Initial featured request",
            )
            featured_request = next(
                (
                    item
                    for item in request_log_entries(base_url)
                    if item.get("method") == "GET" and item.get("path") == featured_path
                ),
                None,
            )
            if (
                featured_request is None
                or featured_request.get("fixture_supported") is not True
                or featured_request.get("fixture_conditions") != []
            ):
                raise AssertionError(
                    "Queryless OpenAPI request was not fixture-supported"
                )
            result = create_fixture(
                base_url,
                featured_request["id"],
                "Queryless fixture smoke check",
                201,
                {"featured": True},
                [],
            )
            if result.get("rule", {}).get("conditions") != []:
                raise AssertionError("Empty fixture conditions were not saved")
            expect_response(
                http_json(f"{base_url}{featured_path}?campaign=spring"),
                201,
                {"featured": True},
                source="rule",
                rule_id=result["rule"]["id"],
                context="Empty-condition fixture replay",
            )
            print("Request-to-fixture CLI smoke check passed.")
        finally:
            stop_server(process)


if __name__ == "__main__":
    main()
