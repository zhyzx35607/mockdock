#!/usr/bin/env python3
"""Browser smoke-test the global scenario switch in the Mockdock UI."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_SPEC = ROOT / "examples" / "scenario_switch" / "openapi.yaml"
STARTUP_TIMEOUT_SECONDS = 15
SCREENSHOT_NAME = "scenario-switch-success.png"
EXPECTED_NAVIGATION_ABORT_REQUESTS = {
    ("GET", "/_mockdock/ordered-response-playback"),
    ("GET", "/_mockdock/request-log"),
    ("GET", "/_mockdock/webhook/events"),
}


def _wait_for_server(process: subprocess.Popen[bytes], output_path: Path) -> str:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    startup_pattern = re.compile(rb"http://127\.0\.0\.1:([1-9][0-9]*)")
    while time.monotonic() < deadline:
        if process.poll() is not None:
            details = output_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"Mockdock exited before startup:\n{details}")
        match = startup_pattern.search(output_path.read_bytes())
        if match:
            base_url = f"http://127.0.0.1:{int(match.group(1))}"
            try:
                import urllib.request

                with urllib.request.urlopen(base_url + "/_mockdock/scenario", timeout=3) as response:
                    if response.status == 200:
                        return base_url
            except OSError:
                pass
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


def _assert_equal(actual: object, expected: object, message: str) -> None:
    if actual != expected:
        raise AssertionError(f"{message}: expected {expected!r}, got {actual!r}")


def _browser_smoke(base_url: str, screenshot_path: Path) -> None:
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(Path.home() / ".cache" / "ms-playwright")
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import expect, sync_playwright
    except ImportError as error:
        raise RuntimeError("Python Playwright is required for the browser smoke check") from error

    expected_http_statuses = {
        "/api/products": {200, 503},
        "/api/products/product-001": {200, 404, 503},
        "/api/health": {200},
    }
    console_errors: list[str] = []
    page_errors: list[str] = []
    server_errors: list[str] = []
    request_failures: list[str] = []
    product_requests: list[str] = []
    expected_console_errors: dict[str, int] = {}
    observations: dict[str, object] = {}
    screenshots: list[Path] = []

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as error:
                raise RuntimeError(f"Could not launch cached Chromium: {error}") from error
            try:
                page = browser.new_page(viewport={"width": 1440, "height": 1000})

                def on_console(message: object) -> None:
                    if getattr(message, "type", None) == "error":
                        message_text = str(getattr(message, "text", message))
                        location = getattr(message, "location", {})
                        location_url = location.get("url", "") if isinstance(location, dict) else ""
                        if message_text.startswith("Failed to load resource:") and expected_console_errors.get(
                            location_url, 0
                        ):
                            expected_console_errors[location_url] -= 1
                            if expected_console_errors[location_url] == 0:
                                del expected_console_errors[location_url]
                            return
                        console_errors.append(message_text)

                def on_response(response: object) -> None:
                    status = int(getattr(response, "status", 0))
                    response_url = str(getattr(response, "url", ""))
                    path = urlsplit(response_url).path.rstrip("/") or "/"
                    if path == "/api/products" or path.startswith("/api/products/"):
                        product_requests.append(response_url)
                    if status in expected_http_statuses.get(path, set()) and status >= 400:
                        expected_console_errors[response_url] = expected_console_errors.get(response_url, 0) + 1
                    if status < 500:
                        return
                    if status not in expected_http_statuses.get(path, set()):
                        server_errors.append(f"{status} {response_url}")

                def on_request_failed(request: object) -> None:
                    failure = getattr(request, "failure", None)
                    detail = failure if isinstance(failure, str) else getattr(failure, "error_text", "")
                    method = str(getattr(request, "method", ""))
                    request_url = str(getattr(request, "url", ""))
                    if detail == "net::ERR_ABORTED" and (method, urlsplit(request_url).path) in EXPECTED_NAVIGATION_ABORT_REQUESTS:
                        return
                    request_failures.append(
                        f"{method} {request_url} {detail}".strip()
                    )

                page.on("console", on_console)
                page.on("pageerror", lambda error: page_errors.append(str(error)))
                page.on("response", on_response)
                page.on("requestfailed", on_request_failed)

                page.goto(base_url + "/", wait_until="domcontentloaded", timeout=15000)
                page.locator("#global-scenario-select").wait_for(state="visible", timeout=15000)
                page.wait_for_function(
                    """() => {
                        const select = document.querySelector('#global-scenario-select');
                        return select && !select.disabled && select.options.length === 4;
                    }""",
                    timeout=15000,
                )

                global_select = page.locator("#global-scenario-select")
                _assert_equal(global_select.input_value(), "", "Initial global scenario")
                scenario_values = global_select.locator("option").evaluate_all(
                    "options => options.map(option => option.value)"
                )
                _assert_equal(
                    scenario_values,
                    ["", "success", "empty", "failure"],
                    "Global scenario inventory",
                )
                _assert_equal(
                    page.locator("#global-scenario-current").inner_text(),
                    "当前全局场景：未启用，沿用各接口原有响应。",
                    "Initial global scenario label",
                )

                page.locator("#routes button.route").first.wait_for(state="visible", timeout=15000)
                route_buttons = page.locator("#routes button.route")
                route_count = route_buttons.count()
                if route_count < 3:
                    raise AssertionError(f"Expected three OpenAPI route buttons, got {route_count}")
                product_route_index = None
                for index in range(route_count):
                    route_path = route_buttons.nth(index).locator(".route-path").inner_text()
                    if route_path == "/api/products":
                        product_route_index = index
                        break
                if product_route_index is None:
                    raise AssertionError("The /api/products route was not rendered")
                route_buttons.nth(product_route_index).click()
                page.locator("#scenario-select").wait_for(state="visible", timeout=10000)
                page.locator("#response-variant-select").wait_for(state="visible", timeout=10000)
                trial_scenario_value = page.locator("#scenario-select").input_value()
                response_variant_value = page.locator("#response-variant-select").input_value()
                response_variant_disabled = page.locator("#response-variant-select").is_disabled()
                response_variants_before = page.evaluate(
                    """async () => {
                        const response = await fetch('/_mockdock/response-variants');
                        return {status: response.status, body: await response.json()};
                    }"""
                )

                def assert_trial_controls_unchanged() -> None:
                    _assert_equal(
                        page.locator("#scenario-select").input_value(),
                        trial_scenario_value,
                        "Single-request scenario selection changed",
                    )
                    _assert_equal(
                        page.locator("#response-variant-select").input_value(),
                        response_variant_value,
                        "Interface default response selection changed",
                    )
                    _assert_equal(
                        page.locator("#response-variant-select").is_disabled(),
                        response_variant_disabled,
                        "Interface default response control state changed",
                    )

                def fetch_json(path: str) -> dict[str, object]:
                    result = page.evaluate(
                        """async path => {
                            const response = await fetch(path);
                            let body = null;
                            try { body = await response.json(); } catch (_) {}
                            return {
                                status: response.status, body,
                                scenario_id: response.headers.get('X-Mockdock-Scenario-Id'),
                                retry_after: response.headers.get('Retry-After')
                            };
                        }""",
                        path,
                    )
                    if not isinstance(result, dict):
                        raise AssertionError(f"Unexpected browser fetch result for {path}: {result!r}")
                    return result

                baseline_health = fetch_json("/api/health")

                def assert_api_state(scenario: str | None) -> dict[str, object]:
                    expected = {
                        "empty": {
                            "/api/products": (200, {"items": [], "total": 0}),
                            "/api/products/product-001": (404, {"code": "PRODUCT_NOT_FOUND", "message": "商品不存在"}),
                        },
                        "failure": {
                            "/api/products": (503, {"code": "PRODUCT_SERVICE_UNAVAILABLE", "message": "商品服务暂时不可用"}),
                            "/api/products/product-001": (503, {"code": "PRODUCT_SERVICE_UNAVAILABLE", "message": "商品服务暂时不可用"}),
                        },
                        "success": {
                            "/api/products": (200, {"items": [
                                {"id": "product-001", "name": "机械键盘", "price": 299},
                                {"id": "product-002", "name": "无线鼠标", "price": 99},
                            ], "total": 2}),
                            "/api/products/product-001": (200, {
                                "id": "product-001", "name": "机械键盘", "price": 299, "stock": 12,
                            }),
                        },
                    }
                    selected = scenario or "success"
                    responses = {}
                    for path, (status, body) in expected[selected].items():
                        result = fetch_json(path)
                        _assert_equal(result.get("status"), status, f"{selected} {path} status")
                        _assert_equal(result.get("body"), body, f"{selected} {path} body")
                        _assert_equal(result.get("scenario_id"), selected, f"{selected} {path} variant")
                        if selected == "failure":
                            _assert_equal(result.get("retry_after"), "1", f"{selected} {path} retry header")
                        responses[path] = result
                    health = fetch_json("/api/health")
                    _assert_equal(health.get("status"), 200, f"{selected} /api/health status")
                    _assert_equal(
                        health.get("body"),
                        {"status": "ok", "service": "scenario-switch"},
                        f"{selected} /api/health body",
                    )
                    _assert_equal(health, baseline_health, f"{selected} uninvolved health response changed")
                    responses["/api/health"] = health
                    return responses

                def wait_for_global_value(value: str) -> None:
                    page.wait_for_function(
                        """expected => {
                            const select = document.querySelector('#global-scenario-select');
                            const panel = document.querySelector('#global-scenario-panel');
                            return select && panel && select.value === expected && panel.getAttribute('aria-busy') === 'false';
                        }""",
                        arg=value,
                        timeout=10000,
                    )

                def set_global_from_ui(value: str) -> None:
                    before_product_requests = len(product_requests)
                    global_select.select_option(value=value)
                    wait_for_global_value(value)
                    after_product_requests = len(product_requests)
                    _assert_equal(
                        after_product_requests,
                        before_product_requests,
                        "Global scenario selection unexpectedly issued a product request",
                    )
                    assert_trial_controls_unchanged()
                    state = fetch_json("/_mockdock/scenario")
                    _assert_equal(state.get("status"), 200, "Scenario state status")
                    body = state.get("body")
                    if not isinstance(body, dict):
                        raise AssertionError(f"Unexpected scenario state: {state!r}")
                    _assert_equal(body.get("scenario"), value or None, "Scenario state value")

                for scenario in ("empty", "failure", "success", ""):
                    set_global_from_ui(scenario)
                    responses = assert_api_state(scenario or None)
                    observations[scenario or "cleared"] = {
                        "selected_global_scenario": scenario or None,
                        "responses": responses,
                    }
                    if scenario:
                        scenario_screenshot = screenshot_path.with_name(f"scenario-switch-{scenario}.png")
                        page.locator("#global-scenario-panel").screenshot(path=str(scenario_screenshot))
                        screenshots.append(scenario_screenshot)
                        with page.expect_response(
                            lambda response: urlsplit(response.url).path == "/_mockdock/request-log"
                        ) as log_response:
                            page.locator("#request-log-tab").click()
                        rows = log_response.value.json()["requests"]
                        for path, label in (("/api/products", "list"), ("/api/products/product-001", "detail")):
                            row = next(row for row in rows if row["path"] == path)
                            record = page.locator(f'#request-log-list .request-record[data-request-id="{row["id"]}"]')
                            record.wait_for(state="visible")
                            if record.get_attribute("open") is None:
                                record.locator("summary").click()
                            response_detail = record.locator(".request-record-content > .request-log-response-detail")
                            expect(response_detail).to_be_visible()
                            snapshot = json.loads(response_detail.locator("pre").inner_text())
                            _assert_equal(snapshot["status"], responses[path]["status"], "Visible response status")
                            _assert_equal(snapshot["body"], responses[path]["body"], "Visible response body")
                            response_screenshot = screenshot_path.with_name(f"scenario-switch-{scenario}-{label}.png")
                            page.screenshot(
                                path=str(response_screenshot),
                                full_page=True,
                                style=".request-log-response-detail pre { max-height: none !important; }",
                            )
                            screenshots.append(response_screenshot)
                            record.locator("summary").click()
                        page.locator("#routes-tab").click()
                        assert_trial_controls_unchanged()

                set_global_from_ui("success")
                page.screenshot(path=str(screenshot_path), full_page=True)
                if not screenshot_path.is_file() or screenshot_path.stat().st_size == 0:
                    raise AssertionError(f"Browser screenshot was not saved: {screenshot_path}")

                page.reload(wait_until="domcontentloaded", timeout=15000)
                page.locator("#global-scenario-select").wait_for(state="visible", timeout=15000)
                page.wait_for_function(
                    """() => {
                        const select = document.querySelector('#global-scenario-select');
                        return select && !select.disabled && select.value === 'success';
                    }""",
                    timeout=15000,
                )
                _assert_equal(
                    page.locator("#global-scenario-current").inner_text(),
                    "当前全局场景：success",
                    "Global scenario after page reload",
                )
                page.locator("#routes button.route").first.wait_for(state="visible", timeout=15000)
                route_buttons = page.locator("#routes button.route")
                product_route_index = next(
                    index
                    for index in range(route_buttons.count())
                    if route_buttons.nth(index).locator(".route-path").inner_text() == "/api/products"
                )
                route_buttons.nth(product_route_index).click()
                page.locator("#scenario-select").wait_for(state="visible", timeout=10000)
                _assert_equal(
                    page.locator("#scenario-select").input_value(),
                    trial_scenario_value,
                    "Single-request scenario changed after reload",
                )
                _assert_equal(
                    page.locator("#response-variant-select").input_value(),
                    response_variant_value,
                    "Interface default response changed after reload",
                )

                external_state = page.evaluate(
                    """async () => {
                        const response = await fetch('/_mockdock/scenario', {
                            method: 'PUT',
                            headers: {'Content-Type': 'application/json'},
                            body: JSON.stringify({scenario: 'failure'})
                        });
                        return {status: response.status, body: await response.json()};
                    }"""
                )
                _assert_equal(external_state.get("status"), 200, "External scenario update status")
                before_refresh_value = global_select.input_value()
                page.locator("#reload-global-scenarios").click()
                wait_for_global_value("failure")
                _assert_equal(
                    page.locator("#global-scenario-current").inner_text(),
                    "当前全局场景：failure",
                    "Global scenario after refresh",
                )
                _assert_equal(before_refresh_value, "success", "Global scenario before refresh")
                assert_trial_controls_unchanged()
                assert_api_state("failure")

                set_global_from_ui("")
                response_variants_after = page.evaluate(
                    """async () => {
                        const response = await fetch('/_mockdock/response-variants');
                        return {status: response.status, body: await response.json()};
                    }"""
                )
                _assert_equal(
                    response_variants_after,
                    response_variants_before,
                    "Global scenario switch persisted interface defaults",
                )

                sentinel = "synthetic-scenario-redaction-check"
                redacted_response = page.evaluate(
                    """async sentinel => {
                        const response = await fetch('/api/health?apiKey=' + encodeURIComponent(sentinel), {
                            headers: {Authorization: 'Bearer ' + sentinel}
                        });
                        return {status: response.status, body: await response.json()};
                    }""",
                    sentinel,
                )
                _assert_equal(redacted_response, {
                    "status": 200, "body": baseline_health["body"],
                }, "Synthetic credential request response")
                request_log = fetch_json("/_mockdock/request-log")
                if sentinel in json.dumps(request_log, ensure_ascii=False):
                    raise AssertionError("Request-log API exposed a synthetic credential")
                page.locator("#request-log-tab").click()
                page.wait_for_function(
                    """() => {
                        const record = document.querySelector('#request-log-list .request-record');
                        return record && record.querySelector('.request-record-path').textContent === '/api/health'
                            && record.textContent.includes('[已脱敏]');
                    }""",
                )
                record = page.locator("#request-log-list .request-record").first
                record.locator("summary").click()
                details = record.locator(".request-log-detail").evaluate_all(
                    """sections => Object.fromEntries(sections.map(section => [
                        section.querySelector('h3').textContent, section.querySelector('pre').textContent
                    ]))"""
                )
                query = json.loads(details["查询参数"])
                headers = {name.lower(): value for name, value in json.loads(details["请求头"]).items()}
                _assert_equal(query, {"apiKey": "[已脱敏]"}, "Redacted query in browser")
                _assert_equal(headers.get("authorization"), "[已脱敏]", "Redacted authorization in browser")
                if sentinel in page.content():
                    raise AssertionError("Browser DOM exposed a synthetic credential")
                redaction_screenshot = screenshot_path.with_name("scenario-switch-redacted-request.png")
                page.screenshot(path=str(redaction_screenshot), full_page=True)
                screenshots.append(redaction_screenshot)

                if console_errors:
                    raise AssertionError(f"Browser console errors: {console_errors!r}")
                if page_errors:
                    raise AssertionError(f"Browser page errors: {page_errors!r}")
                if server_errors:
                    raise AssertionError(f"Unexpected browser HTTP 5xx responses: {server_errors!r}")
                if request_failures:
                    raise AssertionError(f"Browser request failures: {request_failures!r}")
                report = {
                    "captured_at": datetime.now(timezone.utc).isoformat(),
                    "entrypoint": "python -m mockdock --spec examples/scenario_switch/openapi.yaml",
                    "browser": {"name": "Chromium", "version": browser.version, "headless": True},
                    "spec_sha256": hashlib.sha256(EXAMPLE_SPEC.read_bytes()).hexdigest(),
                    "baseline_health": baseline_health,
                    "scenarios": observations,
                    "assertions": {
                        "uninvolved_health_unchanged": True,
                        "interface_defaults_unchanged": True,
                        "single_request_controls_unchanged": True,
                        "reload_and_external_refresh_passed": True,
                        "unexpected_browser_errors": [],
                    },
                    "redaction": {
                        "synthetic_credentials_only": True,
                        "raw_values_absent_from_api_and_dom": True,
                        "query": query,
                        "authorization": headers["authorization"],
                    },
                    "screenshots": [
                        {"file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                        for path in screenshots
                    ],
                }
                report_path = screenshot_path.with_name("browser-results.json")
                report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                print(json.dumps(report, ensure_ascii=False, indent=2))
            finally:
                browser.close()
    except PlaywrightError as error:
        raise AssertionError(f"Browser scenario-switch smoke failed: {error}") from error


def main() -> int:
    screenshot_directory = Path(os.environ.get("TMPDIR") or tempfile.gettempdir())
    screenshot_directory.mkdir(parents=True, exist_ok=True)
    screenshot_path = screenshot_directory / SCREENSHOT_NAME
    with tempfile.TemporaryDirectory(prefix="mockdock-scenario-switch-browser-") as temporary:
        scratch = Path(temporary)
        spec_path = scratch / "openapi.yaml"
        spec_path.write_bytes(EXAMPLE_SPEC.read_bytes())
        log_path = scratch / "server.log"
        environment = os.environ.copy()
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        with log_path.open("wb") as output:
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
                env=environment,
                stdout=output,
                stderr=subprocess.STDOUT,
            )
            try:
                base_url = _wait_for_server(process, log_path)
                print(f"Mockdock ready at {base_url}")
                _browser_smoke(base_url, screenshot_path)
            finally:
                _stop_server(process)
                if process.poll() is None:
                    raise RuntimeError("Mockdock process was not cleaned up")
    print(f"Browser scenario-switch smoke passed; screenshot: {screenshot_path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, ValueError, StopIteration) as error:
        print(f"Browser scenario-switch smoke failed: {error}", file=sys.stderr)
        raise SystemExit(1)
