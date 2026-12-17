#!/usr/bin/env python3
"""Exercise conditional mock responses over HTTP, including persistence."""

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
  title: Conditional mock responses smoke test
  version: 1.0.0
paths:
  /api/conditional:
    get:
      responses:
        '200':
          description: Default GET response
          content:
            application/json:
              example:
                method: GET
                state: default
    post:
      requestBody:
        content:
          application/json:
            schema:
              type: object
      responses:
        '200':
          description: Default POST response
          content:
            application/json:
              example:
                method: POST
                state: default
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


def _start_server(spec_path: Path, output_path: Path) -> tuple[subprocess.Popen[bytes], str]:
    environment = os.environ.copy()
    environment["TMPDIR"] = str(output_path.parent)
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
            cwd=Path(__file__).resolve().parents[1],
            env=environment,
            stdout=output,
            stderr=subprocess.STDOUT,
        )
    try:
        return process, _wait_for_server(process, output_path)
    except BaseException:
        _stop_server(process)
        raise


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
) -> tuple[int, dict[str, str], object]:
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
        response_headers = {
            name.lower(): value for name, value in response.headers.items()
        }
        return response.status, response_headers, decoded


def _create_variant(
    base_url: str,
    route_id: str,
    variant_id: str,
    status_code: int,
    body: dict[str, object],
) -> None:
    status, _, result = _request_json(
        base_url + "/_mockdock/response-variants",
        "POST",
        {
            "route_id": route_id,
            "variant": {
                "id": variant_id,
                "name": variant_id,
                "status": status_code,
                "headers": {"X-Conditional-Response": variant_id},
                "body": body,
            },
        },
    )
    assert status == 201, f"Could not create {variant_id}: HTTP {status}, {result!r}"


def _get_rules() -> list[dict[str, object]]:
    return [
        {
            "id": "get-query-and-header",
            "name": "GET query and header",
            "enabled": True,
            "response_variant_id": "get-priority",
            "conditions": [
                {"source": "method", "op": "equals", "value": "GET"},
                {"source": "query", "key": "mode", "op": "equals", "value": "match"},
                {"source": "header", "key": "X-Plan", "op": "equals", "value": "gold"},
            ],
        },
        {
            "id": "get-header-fallback",
            "name": "GET header fallback",
            "enabled": True,
            "response_variant_id": "get-header",
            "conditions": [
                {"source": "method", "op": "equals", "value": "GET"},
                {"source": "header", "key": "X-Plan", "op": "equals", "value": "gold"},
            ],
        },
        {
            "id": "get-query-fallback",
            "name": "GET query fallback",
            "enabled": True,
            "response_variant_id": "get-query",
            "conditions": [
                {"source": "method", "op": "equals", "value": "GET"},
                {"source": "query", "key": "mode", "op": "equals", "value": "match"},
            ],
        },
    ]


def _post_rules() -> list[dict[str, object]]:
    return [
        {
            "id": "post-write",
            "name": "POST write request",
            "enabled": True,
            "response_variant_id": "post-write",
            "conditions": [
                {"source": "method", "op": "equals", "value": "POST"},
                {"source": "query", "key": "mode", "op": "equals", "value": "write"},
                {"source": "header", "key": "X-Channel", "op": "equals", "value": "api"},
            ],
        }
    ]


def _configure_rules_in_management_ui(
    base_url: str,
    expected_by_route: dict[str, list[dict[str, object]]],
) -> dict[str, list[dict[str, object]]]:
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "Conditional response UI smoke requires Python Playwright and Chromium."
        ) from error

    saved_by_route: dict[str, list[dict[str, object]]] = {}
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page_errors: list[str] = []
                console_errors: list[str] = []
                server_errors: list[str] = []
                page.on("pageerror", lambda error: page_errors.append(str(error)))
                page.on(
                    "console",
                    lambda message: console_errors.append(message.text)
                    if message.type == "error"
                    else None,
                )
                page.on(
                    "response",
                    lambda response: server_errors.append(
                        f"HTTP {response.status} {response.url}"
                    )
                    if response.status >= 500
                    else None,
                )
                page.goto(base_url, wait_until="domcontentloaded")
                page.locator("#request-response-rules").wait_for(
                    state="visible", timeout=10000
                )

                for route_id, expected_rules in expected_by_route.items():
                    method, path = route_id.split(" ", 1)
                    route_buttons = page.locator("#routes button.route")
                    matching_route = None
                    for index in range(route_buttons.count()):
                        candidate = route_buttons.nth(index)
                        if candidate.inner_text().split() == [method, path]:
                            matching_route = candidate
                            break
                    assert matching_route is not None, (
                        f"Management UI is missing route {route_id}"
                    )
                    matching_route.click()
                    panel = page.locator("#request-response-rules")
                    panel.wait_for(state="visible", timeout=10000)

                    for rule_index, expected_rule in enumerate(expected_rules):
                        panel.get_by_role("button", name="新增规则").click()
                        card = panel.locator(".rule-card").nth(rule_index)
                        card.locator('input[aria-label="规则名称"]').fill(
                            str(expected_rule["name"])
                        )
                        card.locator(
                            'select[aria-label="规则返回的响应变体"]'
                        ).select_option(str(expected_rule["response_variant_id"]))

                        conditions = expected_rule["conditions"]
                        assert isinstance(conditions, list)
                        for condition_index, condition in enumerate(conditions):
                            if condition_index:
                                card.locator("button", has_text="添加条件").click()
                                card = panel.locator(".rule-card").nth(rule_index)

                            row = card.locator(".rule-condition").nth(condition_index)
                            source = str(condition["source"])
                            row.locator('select[aria-label="条件来源"]').select_option(
                                source
                            )
                            if source == "method":
                                row.locator('input[aria-label="HTTP 请求方法"]').fill(
                                    str(condition["value"])
                                )
                            else:
                                row.locator(
                                    'input[aria-label="条件名称或 JSON 路径"]'
                                ).fill(str(condition["key"]))
                                row.locator('select[aria-label="条件操作"]').select_option(
                                    str(condition["op"])
                                )
                                if condition["op"] == "equals":
                                    row.locator(
                                        'input[aria-label="条件比较值"]'
                                    ).fill(str(condition["value"]))

                    with page.expect_response(
                        lambda response: response.url.endswith(
                            "/_mockdock/request-response-rules"
                        )
                        and response.request.method == "PUT",
                        timeout=10000,
                    ) as response_info:
                        panel.get_by_role("button", name="保存规则").click()
                    response = response_info.value
                    result = response.json()
                    assert response.status == 200, (
                        f"Management UI could not save {route_id}: "
                        f"HTTP {response.status}, {result!r}"
                    )
                    assert isinstance(result, dict), (
                        f"Unexpected saved-rule response for {route_id}: {result!r}"
                    )
                    saved_rules = result.get("rules")
                    assert isinstance(saved_rules, list), (
                        f"Saved rules missing from UI response for {route_id}: {result!r}"
                    )
                    assert [rule.get("name") for rule in saved_rules] == [
                        rule["name"] for rule in expected_rules
                    ], f"Management UI changed rule order for {route_id}: {saved_rules!r}"
                    assert [rule.get("response_variant_id") for rule in saved_rules] == [
                        rule["response_variant_id"] for rule in expected_rules
                    ], f"Management UI changed response choices for {route_id}: {saved_rules!r}"
                    assert [rule.get("conditions") for rule in saved_rules] == [
                        rule["conditions"] for rule in expected_rules
                    ], f"Management UI changed conditions for {route_id}: {saved_rules!r}"
                    saved_by_route[route_id] = saved_rules

                    status = panel.locator('[role="status"]')
                    page.wait_for_function(
                        "element => element && element.textContent.includes('规则和默认响应已保存')",
                        arg=status.element_handle(),
                        timeout=10000,
                    )
                assert page_errors == [], f"Management UI page errors: {page_errors!r}"
                assert console_errors == [], (
                    f"Management UI console errors: {console_errors!r}"
                )
                assert server_errors == [], (
                    f"Management UI HTTP 5xx responses: {server_errors!r}"
                )
            finally:
                browser.close()
    except PlaywrightError as error:
        raise RuntimeError(f"Management UI browser smoke failed: {error}") from error

    return saved_by_route


def _assert_response(
    base_url: str,
    method: str,
    url: str,
    expected_status: int,
    expected_body: dict[str, object],
    expected_rule_id: str | None,
    headers: dict[str, str] | None = None,
    payload: object | None = None,
    expected_variant_id: str | None = None,
) -> None:
    status, response_headers, body = _request_json(
        base_url + url, method, payload, headers
    )
    assert (status, body) == (expected_status, expected_body), (
        f"{method} {url} returned HTTP {status} and {body!r}"
    )
    expected_source = "rule" if expected_rule_id is not None else "default"
    assert response_headers.get("x-mockdock-match-source") == expected_source, (
        f"{method} {url} reported match source "
        f"{response_headers.get('x-mockdock-match-source')!r}"
    )
    assert response_headers.get("x-mockdock-matched-rule-id") == expected_rule_id, (
        f"{method} {url} reported matched rule "
        f"{response_headers.get('x-mockdock-matched-rule-id')!r}"
    )
    expected_variant_header = expected_variant_id
    assert response_headers.get("x-conditional-response") == expected_variant_header, (
        f"{method} {url} reported variant header "
        f"{response_headers.get('x-conditional-response')!r}"
    )


def _configure_responses(
    base_url: str,
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    get_route = "GET /api/conditional"
    post_route = "POST /api/conditional"
    variants = (
        (get_route, "get-priority", 202, {"state": "priority"}),
        (get_route, "get-header", 203, {"state": "header"}),
        (get_route, "get-query", 206, {"state": "query"}),
        (post_route, "post-write", 201, {"state": "written"}),
    )
    for route_id, variant_id, status_code, body in variants:
        _create_variant(base_url, route_id, variant_id, status_code, body)

    get_rules = _get_rules()
    post_rules = _post_rules()
    saved = _configure_rules_in_management_ui(
        base_url,
        {get_route: get_rules, post_route: post_rules},
    )
    return saved[get_route], saved[post_route]


def _rule_ids_by_name(rules: list[dict[str, object]]) -> dict[str, str]:
    return {
        str(rule["name"]): str(rule["id"])
        for rule in rules
    }


def _exercise_responses(
    base_url: str,
    get_rules: list[dict[str, object]],
    post_rules: list[dict[str, object]],
) -> None:
    get_rule_ids = _rule_ids_by_name(get_rules)
    post_rule_ids = _rule_ids_by_name(post_rules)
    _assert_response(
        base_url,
        "GET",
        "/api/conditional?mode=match",
        202,
        {"state": "priority"},
        get_rule_ids["GET query and header"],
        {"X-Plan": "gold"},
        expected_variant_id="get-priority",
    )
    _assert_response(
        base_url,
        "GET",
        "/api/conditional?mode=other",
        203,
        {"state": "header"},
        get_rule_ids["GET header fallback"],
        {"X-Plan": "gold"},
        expected_variant_id="get-header",
    )
    _assert_response(
        base_url,
        "GET",
        "/api/conditional?mode=match",
        206,
        {"state": "query"},
        get_rule_ids["GET query fallback"],
        {"X-Plan": "silver"},
        expected_variant_id="get-query",
    )
    _assert_response(
        base_url,
        "GET",
        "/api/conditional?mode=other",
        200,
        {"method": "GET", "state": "default"},
        None,
        {"X-Plan": "silver"},
    )
    _assert_response(
        base_url,
        "POST",
        "/api/conditional?mode=write",
        201,
        {"state": "written"},
        post_rule_ids["POST write request"],
        {"X-Channel": "api"},
        {"operation": "write"},
        "post-write",
    )
    _assert_response(
        base_url,
        "POST",
        "/api/conditional?mode=write",
        200,
        {"method": "POST", "state": "default"},
        None,
        {"X-Channel": "other"},
        {"operation": "write"},
    )


def _assert_request_history(
    base_url: str,
    expected_count: int,
    get_rules: list[dict[str, object]],
    post_rules: list[dict[str, object]],
    expected_rule_names: tuple[str, ...],
    expected_defaults: set[tuple[str, str]],
) -> None:
    status, _, payload = _request_json(base_url + "/_mockdock/request-log")
    assert status == 200, f"Request log API returned HTTP {status}"
    assert isinstance(payload, dict), f"Unexpected request log payload: {payload!r}"
    requests = payload.get("requests")
    assert isinstance(requests, list) and len(requests) == expected_count, (
        f"Expected {expected_count} logged requests, got {requests!r}"
    )

    records_by_rule = {
        record.get("matched_rule", {}).get("id"): record
        for record in requests
        if isinstance(record, dict) and isinstance(record.get("matched_rule"), dict)
    }
    expected_by_name = {
        "GET query and header": (
            _rule_ids_by_name(get_rules)["GET query and header"],
            "GET",
            202,
            "get-priority",
        ),
        "GET header fallback": (
            _rule_ids_by_name(get_rules)["GET header fallback"],
            "GET",
            203,
            "get-header",
        ),
        "GET query fallback": (
            _rule_ids_by_name(get_rules)["GET query fallback"],
            "GET",
            206,
            "get-query",
        ),
        "POST write request": (
            _rule_ids_by_name(post_rules)["POST write request"],
            "POST",
            201,
            "post-write",
        ),
    }
    for rule_name in expected_rule_names:
        rule_id, method, status_code, variant_id = expected_by_name[rule_name]
        record = records_by_rule.get(rule_id)
        assert isinstance(record, dict), f"Request log missing rule {rule_id}: {requests!r}"
        assert (record.get("method"), record.get("path"), record.get("status")) == (
            method,
            "/api/conditional",
            status_code,
        ), f"Request log entry for {rule_id} is incorrect: {record!r}"
        assert record.get("response", {}).get("id") == variant_id, (
            f"Request log recorded the wrong response for {rule_id}: {record!r}"
        )

    defaults = [
        record
        for record in requests
        if isinstance(record, dict) and record.get("matched_rule") is None
    ]
    actual_defaults = {
        (record.get("method"), record.get("response", {}).get("id"))
        for record in defaults
    }
    assert actual_defaults == expected_defaults, (
        f"Request log recorded unexpected defaults: {actual_defaults!r}"
    )


def _assert_persisted_configuration(
    base_url: str,
    get_rules: list[dict[str, object]],
    post_rules: list[dict[str, object]],
) -> None:
    status, _, payload = _request_json(
        base_url + "/_mockdock/request-response-rules"
    )
    assert status == 200, f"Rules API returned HTTP {status} after restart"
    assert isinstance(payload, dict), f"Unexpected persisted-rules response: {payload!r}"
    routes = payload.get("routes")
    assert isinstance(routes, list), f"Persisted rules missing routes: {payload!r}"
    routes_by_id = {route.get("id"): route for route in routes if isinstance(route, dict)}
    expected = {
        "GET /api/conditional": [rule["id"] for rule in get_rules],
        "POST /api/conditional": [rule["id"] for rule in post_rules],
    }
    for route_id, expected_rule_ids in expected.items():
        route = routes_by_id.get(route_id)
        assert isinstance(route, dict), f"Persisted route missing: {route_id}"
        assert route.get("configured") is True, f"Rules not marked configured: {route!r}"
        assert route.get("selected") == "default", f"Default response changed: {route!r}"
        saved_rules = route.get("rules")
        assert isinstance(saved_rules, list), f"Persisted rules missing: {route!r}"
        assert [rule.get("id") for rule in saved_rules] == expected_rule_ids, (
            f"Persisted rule priority changed for {route_id}: {saved_rules!r}"
        )


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="mockdock-conditional-responses-") as directory:
        scratch = Path(directory)
        spec_path = scratch / "conditional-mock-responses-openapi.yaml"
        _write_spec(spec_path)

        process, base_url = _start_server(spec_path, scratch / "server-first.log")
        try:
            get_rules, post_rules = _configure_responses(base_url)
            _exercise_responses(base_url, get_rules, post_rules)
            _assert_request_history(
                base_url,
                6,
                get_rules,
                post_rules,
                (
                    "GET query and header",
                    "GET header fallback",
                    "GET query fallback",
                    "POST write request",
                ),
                {("GET", "default"), ("POST", "default")},
            )
        finally:
            _stop_server(process)

        process, base_url = _start_server(spec_path, scratch / "server-restarted.log")
        try:
            _assert_persisted_configuration(base_url, get_rules, post_rules)
            _assert_response(
                base_url,
                "GET",
                "/api/conditional?mode=match",
                202,
                {"state": "priority"},
                _rule_ids_by_name(get_rules)["GET query and header"],
                {"X-Plan": "gold"},
                expected_variant_id="get-priority",
            )
            _assert_response(
                base_url,
                "POST",
                "/api/conditional?mode=write",
                201,
                {"state": "written"},
                _rule_ids_by_name(post_rules)["POST write request"],
                {"X-Channel": "api"},
                {"operation": "write"},
                "post-write",
            )
            _assert_request_history(
                base_url,
                2,
                get_rules,
                post_rules,
                ("GET query and header", "POST write request"),
                set(),
            )
        finally:
            _stop_server(process)

    print(
        "Conditional mock responses smoke passed: method, query, and header "
        "conditions, ordered rules, defaults, request history, and restart persistence."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, ValueError) as error:
        print(f"Conditional mock responses smoke failed: {error}", file=sys.stderr)
        raise SystemExit(1)
