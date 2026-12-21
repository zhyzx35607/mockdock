#!/usr/bin/env python3
"""Verify request-response comparison with real HTTP records and a browser."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
BROWSER_SMOKE = (
    ROOT / "tests" / "browser" / "request-response-compare-e2e-smoke.cjs"
)
STARTUP_TIMEOUT_SECONDS = 10
REQUEST_TIMEOUT_SECONDS = 10
BROWSER_TIMEOUT_SECONDS = 90
PLAYWRIGHT_VERSION = "1.65.2"

FIXTURES = (
    {
        "route_id": "GET /api/compare/fast",
        "path": "/api/compare/fast",
        "variant_id": "compare-fast",
        "status": 202,
        "latency_ms": 40,
        "body": {"case": "fast", "accepted": True},
    },
    {
        "route_id": "GET /api/compare/slow",
        "path": "/api/compare/slow",
        "variant_id": "compare-slow",
        "status": 409,
        "latency_ms": 360,
        "body": {"case": "slow", "error": "conflict"},
    },
)


def _select_temp_root() -> Path:
    candidates = [Path("/tmp"), Path("/var/tmp"), ROOT / ".tmp-request-response-compare"]
    for candidate in candidates:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
        except OSError:
            continue
        if os.access(candidate, os.W_OK | os.X_OK):
            return candidate
    raise RuntimeError("No writable short temporary directory found.")


def _find_browser_executable() -> str:
    candidates = [
        os.environ.get("MOCKDOCK_BROWSER_EXECUTABLE"),
        "google-chrome",
        "google-chrome-stable",
        "chromium",
        "chromium-browser",
    ]
    for candidate in candidates:
        if not candidate:
            continue
        executable = candidate if Path(candidate).is_file() else shutil.which(candidate)
        if executable and Path(executable).is_file():
            return executable
    raise RuntimeError(
        "No system browser found; set MOCKDOCK_BROWSER_EXECUTABLE or install "
        "google-chrome/chromium."
    )


def _write_spec(path: Path) -> None:
    path.write_text(
        """openapi: 3.0.3
info:
  title: Request response comparison smoke test
  version: 1.0.0
paths:
  /api/compare/fast:
    get:
      summary: Fast comparison fixture
      responses:
        '200':
          description: Default response
          content:
            application/json:
              schema:
                type: object
              example:
                default: fast
  /api/compare/slow:
    get:
      summary: Slow comparison fixture
      responses:
        '200':
          description: Default response
          content:
            application/json:
              schema:
                type: object
              example:
                default: slow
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
) -> tuple[int, dict[str, str], bytes]:
    body = (
        None
        if payload is None
        else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    )
    request_headers = dict(headers or {})
    if body is not None:
        request_headers.setdefault("Content-Type", "application/json")
    request = Request(url, data=body, headers=request_headers, method=method)
    try:
        response = urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS)
    except HTTPError as error:
        response = error
    with response:
        return (
            response.status,
            {name.lower(): value for name, value in response.headers.items()},
            response.read(),
        )


def _json_request(
    url: str,
    method: str = "GET",
    payload: object | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], Any]:
    status, response_headers, raw_body = _request(url, method, payload, headers)
    decoded = json.loads(raw_body.decode("utf-8")) if raw_body else None
    return status, response_headers, decoded


def _require_status(status: int, expected: int, context: str, result: object) -> None:
    if status != expected:
        raise AssertionError(f"{context} returned HTTP {status}: {result!r}")


def _seed_and_verify_records(base_url: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for fixture in FIXTURES:
        variant = {
            "id": fixture["variant_id"],
            "name": fixture["variant_id"],
            "status": fixture["status"],
            "headers": {},
            "body": fixture["body"],
            "latency_ms": fixture["latency_ms"],
            "enabled": True,
        }
        status, _, result = _json_request(
            f"{base_url}/_mockdock/response-variants",
            method="POST",
            payload={"route_id": fixture["route_id"], "variant": variant},
        )
        _require_status(status, 201, f"Create {fixture['variant_id']} variant", result)

        status, response_headers, body = _json_request(
            f"{base_url}{fixture['path']}",
            headers={"X-Mockdock-Scenario": fixture["variant_id"]},
        )
        if status != fixture["status"] or body != fixture["body"]:
            raise AssertionError(
                f"{fixture['path']} returned HTTP {status} and {body!r}; "
                f"expected HTTP {fixture['status']} and {fixture['body']!r}"
            )
        if response_headers.get("x-mockdock-scenario-id") != fixture["variant_id"]:
            raise AssertionError(
                f"{fixture['path']} did not use {fixture['variant_id']!r}"
            )
        try:
            elapsed_ms = int(response_headers["x-mockdock-response-time-ms"])
        except (KeyError, ValueError) as error:
            raise AssertionError(
                f"{fixture['path']} response has no valid server duration"
            ) from error
        if elapsed_ms < fixture["latency_ms"] - 15:
            raise AssertionError(
                f"{fixture['path']} took only {elapsed_ms} ms; expected at least "
                f"{fixture['latency_ms'] - 15} ms"
            )
        records.append({**fixture, "elapsed_ms": elapsed_ms})

    if records[1]["elapsed_ms"] - records[0]["elapsed_ms"] < 150:
        raise AssertionError(f"Fixture durations are not distinct enough: {records!r}")

    status, _, payload = _json_request(f"{base_url}/_mockdock/request-log")
    _require_status(status, 200, "Read request history", payload)
    requests = payload.get("requests") if isinstance(payload, dict) else None
    if not isinstance(requests, list) or len(requests) != len(FIXTURES):
        raise AssertionError(f"Expected exactly two seeded history records: {payload!r}")
    by_path = {
        request.get("path"): request
        for request in requests
        if isinstance(request, dict)
    }
    for fixture in FIXTURES:
        record = by_path.get(fixture["path"])
        if not isinstance(record, dict) or record.get("status") != fixture["status"]:
            raise AssertionError(
                f"Seeded history is missing expected response for {fixture['path']}: "
                f"{record!r}"
            )
        response = record.get("response_details")
        if not isinstance(response, dict) or response.get("body") != fixture["body"]:
            raise AssertionError(
                f"Seeded response snapshot is incorrect for {fixture['path']}: "
                f"{response!r}"
            )
    return [by_path[fixture["path"]] for fixture in FIXTURES]


def _install_playwright(scratch: Path) -> tuple[str, dict[str, str]]:
    node = shutil.which("node")
    npm = shutil.which("npm")
    if node is None or npm is None:
        raise RuntimeError("Node.js and npm are required for the browser smoke")
    if not BROWSER_SMOKE.is_file():
        raise RuntimeError(f"Browser smoke script not found: {BROWSER_SMOKE}")

    environment = os.environ.copy()
    environment["PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD"] = "1"
    local_playwright = BROWSER_SMOKE.parent / "node_modules" / "playwright"
    if not local_playwright.is_dir():
        environment["npm_config_cache"] = str(scratch / "npm-cache")
        prefix = scratch / "npm-prefix"
        install = subprocess.run(
            [
                npm,
                "install",
                "--prefix",
                str(prefix),
                "--no-audit",
                "--no-fund",
                "--no-save",
                f"playwright@{PLAYWRIGHT_VERSION}",
            ],
            cwd=ROOT,
            env=environment,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if install.returncode != 0:
            raise RuntimeError(
                "Unable to prepare temporary Playwright dependency:\n"
                f"{install.stdout.strip()}\n{install.stderr.strip()}"
            )

        existing_node_path = environment.get("NODE_PATH")
        environment["NODE_PATH"] = os.pathsep.join(
            part
            for part in (str(prefix / "node_modules"), existing_node_path)
            if part
        )
    environment["MOCKDOCK_BROWSER_EXECUTABLE"] = _find_browser_executable()
    return node, environment


def _run_browser_smoke(
    node: str,
    environment: dict[str, str],
    base_url: str,
    screenshot_path: Path,
) -> None:
    browser_environment = environment.copy()
    browser_environment["MOCKDOCK_BASE_URL"] = base_url
    browser_environment["MOCKDOCK_SCREENSHOT"] = str(screenshot_path)
    result = subprocess.run(
        [node, str(BROWSER_SMOKE)],
        cwd=BROWSER_SMOKE.parent,
        env=browser_environment,
        capture_output=True,
        text=True,
        timeout=BROWSER_TIMEOUT_SECONDS,
        check=False,
    )
    if result.returncode != 0:
        details = "\n".join(
            part for part in (result.stdout.strip(), result.stderr.strip()) if part
        )
        raise RuntimeError(f"Browser request-response comparison smoke failed:\n{details}")
    if result.stdout.strip():
        print(result.stdout.strip())
    if not screenshot_path.is_file():
        raise AssertionError(
            f"Browser smoke succeeded without writing its screenshot: {screenshot_path}"
        )
    print(f"Browser screenshot (comparison): {screenshot_path}")


def main() -> int:
    artifact_directory = ROOT / "artifacts" / "first-request" / "request-response-compare"
    artifact_directory.mkdir(parents=True, exist_ok=True)
    screenshot_path = artifact_directory / "request-response-compare.png"
    output_path = artifact_directory / "server.log"
    temporary_root = _select_temp_root()
    tempfile.tempdir = str(temporary_root)
    os.environ["TMPDIR"] = str(temporary_root)
    try:
        with tempfile.TemporaryDirectory(
            prefix="md-compare-", dir=str(temporary_root)
        ) as directory:
            scratch = Path(directory)
            spec_path = scratch / "request-response-compare-openapi.yaml"
            _write_spec(spec_path)
            node, browser_environment = _install_playwright(scratch)
            server_environment = os.environ.copy()
            server_environment["TMPDIR"] = str(scratch)
            server_environment["PYTHONDONTWRITEBYTECODE"] = "1"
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
                    cwd=ROOT,
                    env=server_environment,
                    stdout=output,
                    stderr=subprocess.STDOUT,
                )
                try:
                    base_url = _wait_for_server(process, output_path)
                    records = _seed_and_verify_records(base_url)
                    _run_browser_smoke(
                        node, browser_environment, base_url, screenshot_path
                    )
                    print(
                        "Seeded comparison records: "
                        + ", ".join(str(record.get("id")) for record in records)
                    )
                finally:
                    _stop_server(process)
    except (
        AssertionError,
        OSError,
        RuntimeError,
        subprocess.SubprocessError,
        ValueError,
    ) as error:
        print(f"Request-response comparison smoke failed: {error}", file=sys.stderr)
        if output_path.is_file():
            details = output_path.read_text(encoding="utf-8", errors="replace")
            print(f"Mockdock server log:\n{details}", file=sys.stderr)
        if screenshot_path.is_file():
            print(f"Browser screenshot retained at: {screenshot_path}", file=sys.stderr)
        print(f"Artifacts retained at: {artifact_directory}", file=sys.stderr)
        return 1
    print(f"Artifacts: {artifact_directory}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (
        AssertionError,
        OSError,
        RuntimeError,
        subprocess.SubprocessError,
        ValueError,
    ) as error:
        print(f"Request-response comparison smoke failed: {error}", file=sys.stderr)
        raise SystemExit(1)
