#!/usr/bin/env python3
"""Exercise route-level latency injection through the browser and real HTTP."""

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
ROUTE_ID = "GET /api/latency-injection"
UNCONFIGURED_ROUTE_ID = "GET /api/latency-injection/unconfigured"
DELAY_MS = 700
UPDATED_DELAY_MS = 1400
MINIMUM_DELAY_DIFFERENCE_MS = 500


def _write_spec(path: Path) -> None:
    path.write_text(
        """openapi: 3.0.3
info:
  title: Route latency injection smoke test
  version: 1.0.0
paths:
  /api/latency-injection:
    get:
      summary: Route with browser-configured latency
      responses:
        '200':
          description: Delayed response
          content:
            application/json:
              example:
                route: delayed
  /api/latency-injection/unconfigured:
    get:
      summary: Route without configured latency
      responses:
        '200':
          description: Immediate response
          content:
            application/json:
              example:
                route: unconfigured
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


def _start_server(
    spec_path: Path, output_path: Path, temporary_directory: Path
) -> tuple[subprocess.Popen[bytes], str]:
    environment = os.environ.copy()
    environment["TMPDIR"] = str(temporary_directory)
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
) -> tuple[int, dict[str, str], object]:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"} if body is not None else {}
    request = Request(url, data=body, headers=headers, method=method)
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


def _route_delay(base_url: str, identifier: str) -> dict[str, object]:
    status, _, result = _request_json(base_url + "/_mockdock/route-delays")
    assert status == 200, f"Route delay API returned HTTP {status}: {result!r}"
    assert isinstance(result, dict), f"Unexpected route delay response: {result!r}"
    routes = result.get("routes")
    assert isinstance(routes, list), f"Route delay response has no routes: {result!r}"
    route = next(
        (item for item in routes if isinstance(item, dict) and item.get("id") == identifier),
        None,
    )
    assert route is not None, f"Route delay API is missing {identifier}: {result!r}"
    print("延迟配置核验：" + json.dumps({
        "状态码": status,
        "路由": identifier,
        "已配置": route.get("configured"),
        "延迟毫秒": route.get("latency_ms"),
    }, ensure_ascii=False))
    return route


def _measure_get(base_url: str, path: str) -> tuple[float, dict[str, str], object]:
    started = time.perf_counter()
    status, headers, body = _request_json(base_url + path)
    elapsed_ms = (time.perf_counter() - started) * 1000
    assert status == 200, f"GET {path} returned HTTP {status}: {body!r}"
    print("延迟请求实测：" + json.dumps({
        "请求": f"GET {path}",
        "状态码": status,
        "响应": body,
        "耗时毫秒": round(elapsed_ms, 1),
        "服务端耗时毫秒": headers.get("x-mockdock-response-time-ms"),
    }, ensure_ascii=False))
    return elapsed_ms, headers, body


def _find_route_button(page, identifier: str):
    method, path = identifier.split(" ", 1)
    buttons = page.locator("#routes button.route")
    for index in range(buttons.count()):
        button = buttons.nth(index)
        if button.inner_text().split() == [method, path]:
            return button
    raise AssertionError(f"Management UI is missing route {identifier}")


def _check_browser_and_http(base_url: str) -> None:
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "Route latency injection smoke requires Python Playwright and Chromium."
        ) from error

    initial_delay = _route_delay(base_url, ROUTE_ID)
    assert initial_delay.get("configured") is False, (
        f"Route should start unconfigured: {initial_delay!r}"
    )
    assert initial_delay.get("latency_ms") == 0, (
        f"Unconfigured route should have zero delay: {initial_delay!r}"
    )
    initial_unconfigured = _route_delay(base_url, UNCONFIGURED_ROUTE_ID)
    assert initial_unconfigured.get("configured") is False, (
        f"Control route should start unconfigured: {initial_unconfigured!r}"
    )

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page_errors: list[str] = []
                console_errors: list[str] = []
                server_errors: list[str] = []
                delay_writes: list[str] = []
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
                page.on(
                    "request",
                    lambda request: delay_writes.append(request.method)
                    if request.url.rstrip("/").endswith("/_mockdock/route-delays")
                    and request.method != "GET"
                    else None,
                )

                page.goto(base_url, wait_until="domcontentloaded")
                panel = page.locator("#route-delay-panel")
                panel.wait_for(state="visible", timeout=10000)
                _find_route_button(page, ROUTE_ID).click()
                panel = page.locator("#route-delay-panel")
                panel.wait_for(state="visible", timeout=10000)
                assert "当前延迟：未设置" in panel.locator('[role="status"]').first.inner_text(), (
                    "Management UI did not identify the route as unconfigured"
                )
                assert panel.get_by_role("button", name="清除延迟").is_disabled(), (
                    "Clear should be disabled for an unconfigured route"
                )

                latency_input = panel.locator('input[type="number"]')
                save_button = panel.get_by_role("button", name="保存延迟")
                for invalid_value, expected_error in (
                    ("-1", "延迟不能为负数"),
                    ("120001", "延迟不能超过 120000 毫秒"),
                ):
                    write_count = len(delay_writes)
                    latency_input.fill(invalid_value)
                    save_button.click()
                    status = panel.locator('[aria-live="polite"]')
                    assert expected_error in status.inner_text(), (
                        f"UI did not reject {invalid_value}: {status.inner_text()!r}"
                    )
                    assert len(delay_writes) == write_count, (
                        "Invalid browser input unexpectedly called the route delay API"
                    )

                latency_input.fill(str(DELAY_MS))
                with page.expect_response(
                    lambda response: response.url.rstrip("/").endswith(
                        "/_mockdock/route-delays"
                    )
                    and response.request.method == "POST",
                    timeout=10000,
                ) as save_response_info:
                    save_button.click()
                save_response = save_response_info.value
                save_result = save_response.json()
                assert save_response.status == 200, (
                    f"UI could not save route latency: HTTP {save_response.status}, "
                    f"{save_result!r}"
                )
                assert isinstance(save_result, dict) and save_result.get("latency_ms") == DELAY_MS, (
                    f"UI saved an unexpected route delay: {save_result!r}"
                )
                panel = page.locator("#route-delay-panel")
                page.wait_for_function(
                    "document.querySelector('#route-delay-panel')?.textContent.includes('已保存并立即生效')",
                    timeout=10000,
                )
                assert "当前延迟：700 毫秒" in panel.locator('[role="status"]').first.inner_text(), (
                    "Management UI did not show the saved delay"
                )
                assert panel.get_by_role("button", name="清除延迟").is_enabled(), (
                    "Clear should be enabled after saving a delay"
                )

                configured = _route_delay(base_url, ROUTE_ID)
                assert configured.get("configured") is True, (
                    f"Saved route is not marked configured: {configured!r}"
                )
                assert configured.get("latency_ms") == DELAY_MS, (
                    f"Saved route latency differs: {configured!r}"
                )
                for latency_ms, expected_error in (
                    (-1, "不能小于 0"),
                    (120001, "不能超过 120000"),
                ):
                    status, _, result = _request_json(
                        base_url + "/_mockdock/route-delays",
                        "POST",
                        {"route_id": ROUTE_ID, "latency_ms": latency_ms},
                    )
                    assert status == 400, (
                        f"Route delay API accepted {latency_ms}: {result!r}"
                    )
                    assert isinstance(result, dict) and expected_error in str(
                        result.get("error", "")
                    ), f"Unexpected route delay validation error: {result!r}"

                delayed_elapsed, delayed_headers, delayed_body = _measure_get(
                    base_url, "/api/latency-injection"
                )
                control_elapsed, control_headers, control_body = _measure_get(
                    base_url, "/api/latency-injection/unconfigured"
                )
                assert delayed_body == {"route": "delayed"}, (
                    f"Unexpected delayed route response: {delayed_body!r}"
                )
                assert control_body == {"route": "unconfigured"}, (
                    f"Unexpected unconfigured route response: {control_body!r}"
                )
                assert delayed_elapsed - control_elapsed >= MINIMUM_DELAY_DIFFERENCE_MS, (
                    "Configured route did not incur the expected real HTTP delay: "
                    f"delayed={delayed_elapsed:.0f}ms, control={control_elapsed:.0f}ms"
                )
                assert int(delayed_headers.get("x-mockdock-response-time-ms", "0")) >= DELAY_MS, (
                    f"Server response timing omitted configured delay: {delayed_headers!r}"
                )
                assert int(control_headers.get("x-mockdock-response-time-ms", "0")) < DELAY_MS // 2, (
                    f"Unconfigured route unexpectedly incurred delay: {control_headers!r}"
                )

                latency_input = page.locator("#route-delay-panel input[type='number']")
                latency_input.fill(str(UPDATED_DELAY_MS))
                with page.expect_response(
                    lambda response: response.url.rstrip("/").endswith(
                        "/_mockdock/route-delays"
                    )
                    and response.request.method == "POST",
                    timeout=10000,
                ) as update_response_info:
                    page.locator("#route-delay-panel").get_by_role(
                        "button", name="保存延迟"
                    ).click()
                update_response = update_response_info.value
                update_result = update_response.json()
                assert update_response.status == 200, (
                    f"UI could not update route latency: HTTP {update_response.status}, "
                    f"{update_result!r}"
                )
                assert isinstance(update_result, dict) and update_result.get("latency_ms") == UPDATED_DELAY_MS, (
                    f"UI saved an unexpected updated route delay: {update_result!r}"
                )
                page.wait_for_function(
                    "document.querySelector('#route-delay-panel')?.textContent.includes('已保存并立即生效')",
                    timeout=10000,
                )
                panel = page.locator("#route-delay-panel")
                assert "当前延迟：1400 毫秒" in panel.locator('[role="status"]').first.inner_text(), (
                    "Management UI did not show the updated delay"
                )
                updated = _route_delay(base_url, ROUTE_ID)
                assert updated.get("configured") is True and updated.get("latency_ms") == UPDATED_DELAY_MS, (
                    f"Updated route latency differs: {updated!r}"
                )

                updated_elapsed, updated_headers, updated_body = _measure_get(
                    base_url, "/api/latency-injection"
                )
                updated_control_elapsed, updated_control_headers, updated_control_body = _measure_get(
                    base_url, "/api/latency-injection/unconfigured"
                )
                assert updated_body == {"route": "delayed"}, (
                    f"Unexpected updated route response: {updated_body!r}"
                )
                assert updated_control_body == {"route": "unconfigured"}, (
                    f"Unexpected control response after update: {updated_control_body!r}"
                )
                assert updated_elapsed - updated_control_elapsed >= MINIMUM_DELAY_DIFFERENCE_MS, (
                    "Updated route did not incur the expected real HTTP delay: "
                    f"updated={updated_elapsed:.0f}ms, "
                    f"control={updated_control_elapsed:.0f}ms"
                )
                assert int(updated_headers.get("x-mockdock-response-time-ms", "0")) >= UPDATED_DELAY_MS, (
                    f"Updated HTTP response omitted the new delay: {updated_headers!r}"
                )
                assert int(updated_headers.get("x-mockdock-response-time-ms", "0")) - int(
                    delayed_headers.get("x-mockdock-response-time-ms", "0")
                ) >= MINIMUM_DELAY_DIFFERENCE_MS, (
                    "Updated route timing did not increase by the configured amount: "
                    f"before={delayed_headers!r}, after={updated_headers!r}"
                )
                assert int(updated_control_headers.get("x-mockdock-response-time-ms", "0")) < DELAY_MS // 2, (
                    f"Unconfigured route unexpectedly incurred delay after update: {updated_control_headers!r}"
                )

                control_config = _route_delay(base_url, UNCONFIGURED_ROUTE_ID)
                assert control_config.get("configured") is False, (
                    f"Control route became configured: {control_config!r}"
                )
                assert control_config.get("latency_ms") == 0, (
                    f"Control route acquired a delay: {control_config!r}"
                )

                page.locator("#route-delay-panel").get_by_role(
                    "button", name="清除延迟"
                ).click()
                page.wait_for_function(
                    "document.querySelector('#route-delay-panel')?.textContent.includes('路由固定延迟已清除')",
                    timeout=10000,
                )
                panel = page.locator("#route-delay-panel")
                assert "当前延迟：未设置" in panel.locator('[role="status"]').first.inner_text(), (
                    "Management UI did not show the cleared delay"
                )
                assert panel.get_by_role("button", name="清除延迟").is_disabled(), (
                    "Clear should be disabled again after clearing the delay"
                )

                cleared = _route_delay(base_url, ROUTE_ID)
                assert cleared.get("configured") is False and cleared.get("latency_ms") == 0, (
                    f"Clearing did not restore unconfigured route state: {cleared!r}"
                )
                cleared_elapsed, cleared_headers, cleared_body = _measure_get(
                    base_url, "/api/latency-injection"
                )
                assert cleared_body == {"route": "delayed"}, (
                    f"Unexpected response after clearing delay: {cleared_body!r}"
                )
                assert delayed_elapsed - cleared_elapsed >= MINIMUM_DELAY_DIFFERENCE_MS, (
                    "Clearing did not remove real HTTP delay: "
                    f"before={delayed_elapsed:.0f}ms, after={cleared_elapsed:.0f}ms"
                )
                assert updated_elapsed - cleared_elapsed >= MINIMUM_DELAY_DIFFERENCE_MS, (
                    "Clearing did not remove real HTTP delay: "
                    f"before={updated_elapsed:.0f}ms, after={cleared_elapsed:.0f}ms"
                )
                assert int(cleared_headers.get("x-mockdock-response-time-ms", "0")) < DELAY_MS // 2, (
                    f"Server still applied a delay after clearing: {cleared_headers!r}"
                )

                assert page_errors == [], f"Management UI page errors: {page_errors!r}"
                assert console_errors == [], f"Management UI console errors: {console_errors!r}"
                assert server_errors == [], f"Management UI HTTP 5xx responses: {server_errors!r}"
            finally:
                browser.close()
    except PlaywrightError as error:
        raise RuntimeError(f"Route latency injection browser smoke failed: {error}") from error


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="mockdock-latency-injection-") as directory:
        temporary_directory = Path(directory)
        spec_path = temporary_directory / "latency-injection-openapi.yaml"
        output_path = temporary_directory / "server.log"
        _write_spec(spec_path)
        process, base_url = _start_server(
            spec_path, output_path, temporary_directory
        )
        try:
            _check_browser_and_http(base_url)
        finally:
            _stop_server(process)
    print(
        "Route latency injection smoke passed: browser validation, configured and "
        "unconfigured HTTP timing, and clear-to-default behavior."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, ValueError) as error:
        print(f"Route latency injection smoke failed: {error}", file=sys.stderr)
        raise SystemExit(1)
