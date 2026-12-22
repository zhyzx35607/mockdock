#!/usr/bin/env python3
"""Verify retry response playback over HTTP and through the browser UI."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
BROWSER_SMOKE = ROOT / "tests" / "browser" / "response-sequence-e2e-smoke.cjs"
STARTUP_TIMEOUT_SECONDS = 15
REQUEST_TIMEOUT_SECONDS = 5
BROWSER_TIMEOUT_SECONDS = 90
RETRY_ROUTE = "GET /api/jobs/{jobId}"
PAYMENT_ROUTE = "GET /api/payments/{paymentId}"
HEALTH_ROUTE = "GET /api/health/{region}"
RETRY_SPEC = """\
openapi: 3.0.3
info:
  title: 重试响应序列烟测
  version: 1.0.0
paths:
  /api/jobs/{jobId}:
    get:
      parameters:
        - name: jobId
          in: path
          required: true
          schema:
            type: string
      responses:
        '200':
          description: 作业已完成
          content:
            application/json:
              example:
                jobId: job-482
                status: completed
  /api/payments/{paymentId}:
    get:
      parameters:
        - name: paymentId
          in: path
          required: true
          schema:
            type: string
      responses:
        '200':
          description: 付款默认响应
          content:
            application/json:
              example:
                status: payment-default
  /api/health/{region}:
    get:
      parameters:
        - name: region
          in: path
          required: true
          schema:
            type: string
      responses:
        '200':
          description: 健康检查默认响应
          content:
            application/json:
              example:
                status: ready
"""


class EvidenceRecorder:
    """Persist concise, machine-readable evidence for the response-sequence smoke."""

    def __init__(self, log_path: Path) -> None:
        self.log_path = log_path
        self.jsonl_path = log_path.with_suffix(".jsonl")
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.log_path.write_text("", encoding="utf-8")
        self.jsonl_path.write_text("", encoding="utf-8")
        self.sequence = 0

    def _append(self, line: str) -> None:
        with self.log_path.open("a", encoding="utf-8") as output:
            output.write(line + "\n")
        print(line)

    def record_http(
        self,
        method: str,
        url: str,
        status: int,
        headers: dict[str, str],
        body: Any,
    ) -> None:
        self.sequence += 1
        path = urlsplit(url).path or "/"
        selected_headers = {
            name: headers[name]
            for name in (
                "x-mockdock-scenario-id",
                "x-mockdock-match-source",
                "retry-after",
            )
            if name in headers
        }
        entry = {
            "sequence": self.sequence,
            "method": method,
            "url": url,
            "path": path,
            "status": status,
            "headers": selected_headers,
            "body": body,
        }
        with self.jsonl_path.open("a", encoding="utf-8") as output:
            output.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
        variant = selected_headers.get("x-mockdock-scenario-id", "-")
        match_source = selected_headers.get("x-mockdock-match-source", "-")
        retry_after = selected_headers.get("retry-after", "-")
        body_text = json.dumps(body, ensure_ascii=False, sort_keys=True)
        self._append(
            f"[{self.sequence:03d}] HTTP {method} {path} -> HTTP {status}; "
            f"variant={variant}; match_source={match_source}; "
            f"retry_after={retry_after}; body={body_text}"
        )

    def note(self, message: str) -> None:
        self._append(f"NOTE {message}")

    def record_state(self, route_id: str, state: dict[str, Any]) -> None:
        fields = " ".join(
            f"{key}={state.get(key)!r}"
            for key in (
                "current_step",
                "current_repeat",
                "requests_in_step",
                "total_requests",
                "completed",
                "held",
            )
        )
        self._append(f"STATE {route_id} {fields}")


_ACTIVE_EVIDENCE_RECORDER: EvidenceRecorder | None = None


def set_evidence_recorder(recorder: EvidenceRecorder | None) -> None:
    global _ACTIVE_EVIDENCE_RECORDER
    _ACTIVE_EVIDENCE_RECORDER = recorder


def create_artifact_directory(prefix: str) -> Path:
    configured_root = os.environ.get("MOCKDOCK_ARTIFACT_DIR")
    if configured_root:
        artifact_directory = Path(configured_root) / prefix
        artifact_directory.mkdir(parents=True, exist_ok=True)
        return artifact_directory
    return Path(
        tempfile.mkdtemp(
            prefix=f"{prefix}-artifacts-",
            dir=tempfile.gettempdir(),
        )
    )


def persist_browser_output(
    screenshot_path: Path,
    stdout: str | bytes | None,
    stderr: str | bytes | None,
) -> tuple[Path, Path]:
    def normalize(value: str | bytes | None) -> str:
        if value is None:
            return ""
        if isinstance(value, bytes):
            return value.decode("utf-8", errors="replace")
        return value

    stdout_path = screenshot_path.parent / "browser.stdout.log"
    stderr_path = screenshot_path.parent / "browser.stderr.log"
    stdout_path.write_text(normalize(stdout), encoding="utf-8")
    stderr_path.write_text(normalize(stderr), encoding="utf-8")
    return stdout_path, stderr_path


def reserve_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def http_json(
    url: str,
    method: str = "GET",
    payload: object | None = None,
) -> tuple[int, dict[str, str], Any]:
    data = (
        None
        if payload is None
        else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    )
    headers = {"Content-Type": "application/json"} if data is not None else {}
    request = Request(url, data=data, method=method, headers=headers)
    try:
        response = urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS)
    except HTTPError as error:
        response = error

    with response:
        response_headers = {
            name.lower(): value for name, value in response.headers.items()
        }
        raw_body = response.read()
        if not raw_body:
            body = None
        else:
            try:
                body = json.loads(raw_body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                raise AssertionError(
                    f"{method} {url} returned a non-JSON response: "
                    f"{raw_body[:200]!r}"
                ) from error
        if _ACTIVE_EVIDENCE_RECORDER is not None:
            _ACTIVE_EVIDENCE_RECORDER.record_http(
                method,
                url,
                response.status,
                response_headers,
                body,
            )
        return response.status, response_headers, body


def require_status(
    status: int,
    expected_status: int,
    description: str,
    body: Any,
) -> None:
    if status != expected_status:
        raise AssertionError(
            f"{description} returned HTTP {status}; expected HTTP "
            f"{expected_status}; response was {body!r}"
        )


def stop_server(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def wait_until_ready(
    process: subprocess.Popen[bytes], base_url: str, log_path: Path
) -> None:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    last_error: Exception | None = None

    while time.monotonic() < deadline:
        if process.poll() is not None:
            details = log_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(
                f"Mockdock exited before becoming ready ({process.returncode}):\n"
                f"{details}"
            )
        try:
            status, _, _ = http_json(
                f"{base_url}/_mockdock/ordered-response-playback"
            )
            if status == 200:
                return
        except (OSError, URLError, AssertionError) as error:
            last_error = error
        time.sleep(0.05)

    details = log_path.read_text(encoding="utf-8", errors="replace")
    raise RuntimeError(
        f"Mockdock did not become ready within {STARTUP_TIMEOUT_SECONDS} seconds; "
        f"last connection error: {last_error}\n{details}"
    )


def start_server(
    spec_path: Path, log_path: Path
) -> tuple[subprocess.Popen[bytes], str]:
    port = reserve_port()
    with log_path.open("wb") as log_file:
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
                str(port),
            ],
            cwd=ROOT,
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
    base_url = f"http://127.0.0.1:{port}"
    try:
        wait_until_ready(process, base_url, log_path)
    except BaseException:
        stop_server(process)
        raise
    return process, base_url


def create_variant(
    base_url: str,
    route_id: str,
    variant_id: str,
    name: str,
    status: int,
    headers: dict[str, str],
    body: dict[str, object],
) -> None:
    result_status, _, result = http_json(
        f"{base_url}/_mockdock/response-variants",
        "POST",
        {
            "route_id": route_id,
            "variant": {
                "id": variant_id,
                "name": name,
                "status": status,
                "enabled": True,
                "headers": headers,
                "body_type": "json",
                "body": body,
            },
        },
    )
    require_status(result_status, 201, f"create variant {variant_id}", result)
    if not isinstance(result, dict) or result.get("variant", {}).get("id") != variant_id:
        raise AssertionError(f"Creating variant {variant_id} returned {result!r}")


def configure_sequence(
    base_url: str, route_id: str, steps: list[dict[str, object]]
) -> None:
    status, _, result = http_json(
        f"{base_url}/_mockdock/ordered-response-playback",
        "PUT",
        {"route_id": route_id, "steps": steps, "mode": "hold"},
    )
    require_status(status, 200, f"configure sequence for {route_id}", result)
    if not isinstance(result, dict) or result.get("configured") is not True:
        raise AssertionError(f"Sequence for {route_id} was not configured: {result!r}")


def reset_sequence(base_url: str, route_id: str) -> None:
    if _ACTIVE_EVIDENCE_RECORDER is not None:
        _ACTIVE_EVIDENCE_RECORDER.note(f"reset requested route={route_id}")
    status, _, result = http_json(
        f"{base_url}/_mockdock/ordered-response-playback/reset",
        "POST",
        {"route_id": route_id},
    )
    require_status(status, 200, f"reset sequence for {route_id}", result)
    if not isinstance(result, dict) or result.get("current_step") != 1:
        raise AssertionError(f"Sequence reset did not return to step one: {result!r}")
    if result.get("total_requests") != 0 or result.get("completed"):
        raise AssertionError(f"Sequence reset did not clear progress: {result!r}")
    if _ACTIVE_EVIDENCE_RECORDER is not None:
        _ACTIVE_EVIDENCE_RECORDER.note(
            f"reset completed route={route_id} current_step=1 total_requests=0"
        )


def playback_state(base_url: str, route_id: str) -> dict[str, Any]:
    status, _, result = http_json(
        f"{base_url}/_mockdock/ordered-response-playback"
    )
    require_status(status, 200, "read ordered playback state", result)
    if not isinstance(result, dict) or not isinstance(result.get("routes"), list):
        raise AssertionError(f"Unexpected ordered playback response: {result!r}")
    for route in result["routes"]:
        if isinstance(route, dict) and route.get("id") == route_id:
            return route
    raise AssertionError(f"Ordered playback response has no route {route_id!r}")


def assert_state(
    base_url: str, route_id: str, expected: dict[str, object]
) -> dict[str, Any]:
    state = playback_state(base_url, route_id)
    if _ACTIVE_EVIDENCE_RECORDER is not None:
        _ACTIVE_EVIDENCE_RECORDER.record_state(route_id, state)
    mismatches = {
        key: {"expected": value, "actual": state.get(key)}
        for key, value in expected.items()
        if state.get(key) != value
    }
    if mismatches:
        raise AssertionError(f"Playback state for {route_id} differs: {mismatches!r}")
    return state


def assert_route_response(
    base_url: str,
    path: str,
    expected_status: int,
    expected_body: dict[str, object],
    expected_variant_id: str,
    retry_after: str | None,
    match_source: str = "sequence",
) -> None:
    status, headers, body = http_json(f"{base_url}{path}")
    require_status(status, expected_status, f"GET {path}", body)
    if body != expected_body:
        raise AssertionError(f"GET {path} body {body!r} != {expected_body!r}")
    if headers.get("x-mockdock-scenario-id") != expected_variant_id:
        raise AssertionError(
            f"GET {path} response variant was "
            f"{headers.get('x-mockdock-scenario-id')!r}, "
            f"expected {expected_variant_id!r}"
        )
    if headers.get("retry-after") != retry_after:
        raise AssertionError(
            f"GET {path} Retry-After was {headers.get('retry-after')!r}, "
            f"expected {retry_after!r}"
        )
    if headers.get("x-mockdock-match-source") != match_source:
        raise AssertionError(
            f"GET {path} match source was "
            f"{headers.get('x-mockdock-match-source')!r}, expected {match_source!r}"
        )


def prepare_playwright() -> tuple[str, dict[str, str]]:
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("Node.js is required for the browser smoke")
    if not BROWSER_SMOKE.is_file():
        raise RuntimeError(f"Browser smoke script not found: {BROWSER_SMOKE}")
    try:
        playwright = distribution("playwright")
    except PackageNotFoundError as error:
        raise RuntimeError(
            "Python Playwright must be installed before the browser smoke; "
            "run python -m pip install playwright and "
            "python -m playwright install chromium"
        ) from error

    driver_path = Path(playwright.locate_file("playwright/driver/package")).resolve()
    if not (driver_path / "index.js").is_file():
        raise RuntimeError(
            f"Python Playwright's bundled JavaScript driver is missing: {driver_path}; "
            "reinstall the Python playwright package"
        )

    environment = os.environ.copy()
    environment["MOCKDOCK_PLAYWRIGHT_MODULE"] = str(driver_path)
    return node, environment


def run_browser_smoke(
    node: str,
    environment: dict[str, str],
    base_url: str,
    screenshot_path: Path,
    ) -> int:
    screenshot_paths = {
        "configuration": screenshot_path.with_name(
            f"{screenshot_path.stem}-saved-configuration.png"
        ),
        "progress": screenshot_path.with_name(
            f"{screenshot_path.stem}-request-progress.png"
        ),
        "reset": screenshot_path.with_name(f"{screenshot_path.stem}-reset.png"),
    }
    browser_environment = environment.copy()
    browser_environment["MOCKDOCK_BASE_URL"] = base_url
    browser_environment["MOCKDOCK_SCREENSHOT"] = str(screenshot_path)
    browser_environment["MOCKDOCK_CONFIGURATION_SCREENSHOT"] = str(
        screenshot_paths["configuration"]
    )
    browser_environment["MOCKDOCK_PROGRESS_SCREENSHOT"] = str(
        screenshot_paths["progress"]
    )
    browser_environment["MOCKDOCK_RESET_SCREENSHOT"] = str(screenshot_paths["reset"])
    try:
        result = subprocess.run(
            [node, str(BROWSER_SMOKE)],
            cwd=BROWSER_SMOKE.parent,
            env=browser_environment,
            capture_output=True,
            text=True,
            timeout=BROWSER_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        persist_browser_output(screenshot_path, error.stdout, error.stderr)
        raise
    except BaseException:
        persist_browser_output(screenshot_path, None, None)
        raise
    persist_browser_output(screenshot_path, result.stdout, result.stderr)
    if result.returncode != 0:
        details = "\n".join(
            part for part in (result.stdout.strip(), result.stderr.strip()) if part
        )
        raise RuntimeError(f"Browser response-sequence smoke failed:\n{details}")
    if result.stdout.strip():
        print(result.stdout.strip())
    if not screenshot_path.is_file():
        raise AssertionError(
            f"Browser smoke succeeded without writing its screenshot: {screenshot_path}"
        )
    missing_screenshots = [
        str(path) for path in screenshot_paths.values() if not path.is_file()
    ]
    if missing_screenshots:
        raise AssertionError(
            "Browser smoke succeeded without writing stage screenshots: "
            + ", ".join(missing_screenshots)
        )
    for stage, path in screenshot_paths.items():
        print(f"Browser screenshot ({stage}): {path}")
    return result.returncode


def verify_http_sequence(base_url: str) -> None:
    retry_body = {
        "jobId": "job-482",
        "error": "JOB_SERVICE_UNAVAILABLE",
        "message": "作业状态暂时无法获取，请稍后重试。",
        "retryable": True,
    }
    completed_body = {
        "jobId": "job-482",
        "status": "completed",
        "result": {
            "reportId": "report-731",
            "downloadUrl": "/api/reports/report-731",
        },
    }
    payment_pending = {"status": "processing"}
    payment_settled = {"status": "settled"}

    if _ACTIVE_EVIDENCE_RECORDER is not None:
        _ACTIVE_EVIDENCE_RECORDER.note(
            "verify retry route sequence: HTTP 503, HTTP 503, HTTP 200, held HTTP 200"
        )
    assert_state(
        base_url,
        RETRY_ROUTE,
        {"configured": True, "current_step": 1, "total_requests": 0},
    )
    assert_state(
        base_url,
        PAYMENT_ROUTE,
        {"configured": True, "current_step": 1, "total_requests": 0},
    )

    if _ACTIVE_EVIDENCE_RECORDER is not None:
        _ACTIVE_EVIDENCE_RECORDER.note("retry route attempt=1 expected=HTTP 503")
    assert_route_response(
        base_url,
        "/api/jobs/job-482",
        503,
        retry_body,
        "temporarily-unavailable",
        "1",
    )
    assert_state(
        base_url,
        RETRY_ROUTE,
        {"current_step": 1, "current_repeat": 1, "total_requests": 1},
    )
    assert_state(
        base_url,
        PAYMENT_ROUTE,
        {"current_step": 1, "total_requests": 0},
    )

    if _ACTIVE_EVIDENCE_RECORDER is not None:
        _ACTIVE_EVIDENCE_RECORDER.note(
            "companion payment route attempt=1 expected=HTTP 202"
        )
    assert_route_response(
        base_url,
        "/api/payments/payment-200",
        202,
        payment_pending,
        "payment-processing",
        None,
    )
    assert_state(
        base_url,
        PAYMENT_ROUTE,
        {"current_step": 1, "total_requests": 1, "completed": False},
    )
    assert_state(
        base_url,
        RETRY_ROUTE,
        {"current_step": 1, "total_requests": 1},
    )

    if _ACTIVE_EVIDENCE_RECORDER is not None:
        _ACTIVE_EVIDENCE_RECORDER.note("retry route attempt=2 expected=HTTP 503")
    assert_route_response(
        base_url,
        "/api/jobs/job-482",
        503,
        retry_body,
        "temporarily-unavailable",
        "1",
    )
    assert_state(
        base_url,
        RETRY_ROUTE,
        {"current_step": 1, "current_repeat": 2, "total_requests": 2},
    )
    assert_state(
        base_url,
        PAYMENT_ROUTE,
        {"current_step": 1, "total_requests": 1},
    )

    if _ACTIVE_EVIDENCE_RECORDER is not None:
        _ACTIVE_EVIDENCE_RECORDER.note("retry route attempt=3 expected=HTTP 200")
    assert_route_response(
        base_url,
        "/api/jobs/job-482",
        200,
        completed_body,
        "completed",
        None,
    )
    assert_state(
        base_url,
        RETRY_ROUTE,
        {"current_step": 2, "current_repeat": 1, "total_requests": 3, "completed": True},
    )
    assert_state(
        base_url,
        PAYMENT_ROUTE,
        {"current_step": 1, "total_requests": 1},
    )

    if _ACTIVE_EVIDENCE_RECORDER is not None:
        _ACTIVE_EVIDENCE_RECORDER.note(
            "retry route attempt=4 expected=held HTTP 200 on final step"
        )
    assert_route_response(
        base_url,
        "/api/jobs/job-482",
        200,
        completed_body,
        "completed",
        None,
    )
    assert_state(
        base_url,
        RETRY_ROUTE,
        {"current_step": 2, "current_repeat": 1, "total_requests": 4, "held": True},
    )

    if _ACTIVE_EVIDENCE_RECORDER is not None:
        _ACTIVE_EVIDENCE_RECORDER.note(
            "companion payment route attempt=2 expected=HTTP 200"
        )
    assert_route_response(
        base_url,
        "/api/payments/payment-200",
        200,
        payment_settled,
        "payment-settled",
        None,
    )
    assert_state(
        base_url,
        PAYMENT_ROUTE,
        {"current_step": 2, "total_requests": 2, "completed": True},
    )

    reset_sequence(base_url, RETRY_ROUTE)
    assert_state(
        base_url,
        PAYMENT_ROUTE,
        {"current_step": 2, "total_requests": 2, "completed": True},
    )
    assert_state(
        base_url,
        RETRY_ROUTE,
        {"current_step": 1, "current_repeat": 0, "total_requests": 0},
    )
    assert_route_response(
        base_url,
        "/api/jobs/job-482",
        503,
        retry_body,
        "temporarily-unavailable",
        "1",
    )
    assert_state(
        base_url,
        RETRY_ROUTE,
        {"current_step": 1, "current_repeat": 1, "total_requests": 1},
    )

    if _ACTIVE_EVIDENCE_RECORDER is not None:
        _ACTIVE_EVIDENCE_RECORDER.note(
            "ordinary health route verification expected=HTTP 200 default response"
        )
    status, headers, body = http_json(f"{base_url}/api/health/us-east")
    require_status(status, 200, "GET unconfigured health route", body)
    if body != {"status": "ready"}:
        raise AssertionError(f"Default health response was {body!r}")
    if headers.get("x-mockdock-match-source") != "default":
        raise AssertionError(
            "Unconfigured health route did not use its default response: "
            f"{headers.get('x-mockdock-match-source')!r}"
        )
    assert_state(
        base_url,
        HEALTH_ROUTE,
        {"configured": False, "current_step": None, "total_requests": 0},
    )
    assert_state(base_url, RETRY_ROUTE, {"current_step": 1, "total_requests": 1})
    assert_state(base_url, PAYMENT_ROUTE, {"current_step": 2, "total_requests": 2})
    print("PASS: 503, 503, 200, held 200 and reset-to-503 responses verified over HTTP")
    print("PASS: companion sequence progresses independently; default route is unchanged")
    if _ACTIVE_EVIDENCE_RECORDER is not None:
        _ACTIVE_EVIDENCE_RECORDER.note("verification complete: sequence and route isolation passed")


def prepare_variants_and_companion_sequence(base_url: str) -> None:
    create_variant(
        base_url,
        RETRY_ROUTE,
        "temporarily-unavailable",
        "暂时不可用",
        503,
        {"Retry-After": "1"},
        {
            "jobId": "job-482",
            "error": "JOB_SERVICE_UNAVAILABLE",
            "message": "作业状态暂时无法获取，请稍后重试。",
            "retryable": True,
        },
    )
    create_variant(
        base_url,
        RETRY_ROUTE,
        "completed",
        "作业已完成",
        200,
        {"X-Job-State": "completed"},
        {
            "jobId": "job-482",
            "status": "completed",
            "result": {
                "reportId": "report-731",
                "downloadUrl": "/api/reports/report-731",
            },
        },
    )
    create_variant(
        base_url,
        PAYMENT_ROUTE,
        "payment-processing",
        "付款处理中",
        202,
        {},
        {"status": "processing"},
    )
    create_variant(
        base_url,
        PAYMENT_ROUTE,
        "payment-settled",
        "付款已结算",
        200,
        {},
        {"status": "settled"},
    )
    configure_sequence(
        base_url,
        PAYMENT_ROUTE,
        [
            {"variant_id": "payment-processing", "repeat": 1},
            {"variant_id": "payment-settled", "repeat": 1},
        ],
    )


def main() -> int:
    artifact_directory = create_artifact_directory("mockdock-response-sequence")
    evidence_recorder = EvidenceRecorder(artifact_directory / "http-sequence.log")
    set_evidence_recorder(evidence_recorder)
    with tempfile.TemporaryDirectory(
        prefix="mockdock-response-sequence-", dir=tempfile.gettempdir()
    ) as temporary_directory:
        scratch = Path(temporary_directory)
        spec_path = scratch / "openapi.yaml"
        log_path = scratch / "mockdock.log"
        screenshot_path = artifact_directory / "response-sequence.png"
        process: subprocess.Popen[bytes] | None = None
        try:
            spec_path.write_text(RETRY_SPEC, encoding="utf-8")
            node, browser_environment = prepare_playwright()
            process, base_url = start_server(spec_path, log_path)
            prepare_variants_and_companion_sequence(base_url)

            run_browser_smoke(node, browser_environment, base_url, screenshot_path)
            reset_sequence(base_url, RETRY_ROUTE)
            verify_http_sequence(base_url)
        except (
            AssertionError,
            FileNotFoundError,
            OSError,
            RuntimeError,
            subprocess.SubprocessError,
            URLError,
        ) as error:
            print(f"Response-sequence smoke failed: {error}", file=sys.stderr)
            if log_path.is_file():
                details = log_path.read_text(encoding="utf-8", errors="replace")
                print(f"Mockdock server log:\n{details}", file=sys.stderr)
            if screenshot_path.is_file():
                print(f"Browser screenshot retained at: {screenshot_path}", file=sys.stderr)
            for browser_log in (
                artifact_directory / "browser.stdout.log",
                artifact_directory / "browser.stderr.log",
            ):
                if browser_log.is_file():
                    print(f"Browser output retained at: {browser_log}", file=sys.stderr)
            print(
                f"HTTP sequence evidence retained at: {artifact_directory / 'http-sequence.log'}",
                file=sys.stderr,
            )
            print(f"Artifacts retained at: {artifact_directory}", file=sys.stderr)
            return 1
        finally:
            if process is not None:
                stop_server(process)
            if spec_path.is_file():
                shutil.copyfile(spec_path, artifact_directory / "openapi.yaml")
            if log_path.is_file():
                shutil.copyfile(log_path, artifact_directory / "mockdock.log")
            set_evidence_recorder(None)

    print(f"Response-sequence smoke passed; artifacts: {artifact_directory}")
    print(f"Browser screenshot (complete flow): {screenshot_path}")
    print(f"HTTP sequence evidence: {artifact_directory / 'http-sequence.log'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
