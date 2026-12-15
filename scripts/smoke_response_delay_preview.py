#!/usr/bin/env python3
"""Verify response-delay configuration and timing through Mockdock's HTTP APIs."""

from __future__ import annotations

import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_SPEC = ROOT / "examples" / "openapi.yaml"
ROUTE_ID = "GET /users"
DELAY_MS = 220
MINIMUM_DELAY_MS = 180
STARTUP_TIMEOUT_SECONDS = 10


def reserve_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def request_json(
    url: str,
    method: str = "GET",
    payload: object | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], object]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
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
        body = json.loads(response.read().decode("utf-8"))
        return response.status, response_headers, body


def wait_until_ready(process: subprocess.Popen[str], base_url: str) -> None:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if process.poll() is not None:
            output, _ = process.communicate()
            raise RuntimeError(f"Mockdock exited during startup:\n{output}")
        try:
            status, _, _ = request_json(f"{base_url}/__mockdock/health")
            if status == 200:
                return
        except (OSError, URLError, json.JSONDecodeError):
            pass
        time.sleep(0.05)
    raise RuntimeError(
        f"Mockdock did not become ready within {STARTUP_TIMEOUT_SECONDS} seconds"
    )


def stop_server(process: subprocess.Popen[str]) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)
    if process.stdout:
        process.stdout.close()


def route_config(base_url: str) -> dict[str, object]:
    status, _, body = request_json(f"{base_url}/_mockdock/response-variants")
    routes = body.get("routes", []) if isinstance(body, dict) else []
    route = next(
        (
            item
            for item in routes
            if isinstance(item, dict) and item.get("id") == ROUTE_ID
        ),
        None,
    )
    if status != 200 or route is None:
        raise AssertionError(
            f"Could not find response configuration for {ROUTE_ID}: {body!r}"
        )
    return route


def selected_variant(route: dict[str, object]) -> dict[str, object]:
    selected_id = route.get("selected")
    variants = route.get("variants", [])
    selected = next(
        (
            item
            for item in variants
            if isinstance(item, dict) and item.get("id") == selected_id
        ),
        None,
    )
    if selected is None:
        raise AssertionError(f"No selected response variant found: {route!r}")
    return selected


def delete_variant(base_url: str, variant_id: str) -> None:
    status, _, body = request_json(
        f"{base_url}/_mockdock/response-variants",
        "DELETE",
        {"route_id": ROUTE_ID, "variant_id": variant_id},
    )
    if status != 200 or not isinstance(body, dict) or body.get("deleted") != variant_id:
        raise AssertionError(f"Could not delete temporary response variant: {body!r}")


def main() -> int:
    if not EXAMPLE_SPEC.is_file():
        raise FileNotFoundError(f"OpenAPI example not found: {EXAMPLE_SPEC}")

    with tempfile.TemporaryDirectory(
        prefix="mockdock-response-delay-preview-"
    ) as directory:
        spec = Path(directory) / "openapi.yaml"
        shutil.copyfile(EXAMPLE_SPEC, spec)
        port = reserve_port()
        base_url = f"http://127.0.0.1:{port}"
        process = subprocess.Popen(
            [
                sys.executable,
                "-u",
                "-m",
                "mockdock",
                "--spec",
                str(spec),
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        temporary_variant_id = f"smoke-delay-{time.time_ns()}"
        variant_created = False
        try:
            wait_until_ready(process, base_url)

            default = selected_variant(route_config(base_url))
            default_id = default.get("id")
            if (
                default.get("latency_ms") != 0
                or default.get("latency_mode") != "fixed"
                or default.get("latency_min_ms") != 0
                or default.get("latency_max_ms") != 0
            ):
                raise AssertionError(
                    f"Default response should have zero delay: {default!r}"
                )

            baseline_status, baseline_headers, baseline_body = request_json(
                f"{base_url}/users"
            )
            if (
                baseline_status != default.get("status")
                or baseline_body != default.get("body")
                or baseline_headers.get("x-mockdock-scenario-id") != default_id
            ):
                raise AssertionError(
                    "Default HTTP response did not match the selected variant"
                )

            started = time.monotonic()
            baseline_status, baseline_headers, baseline_body = request_json(
                f"{base_url}/users"
            )
            baseline_elapsed_ms = (time.monotonic() - started) * 1000
            baseline_server_ms = int(
                baseline_headers.get("x-mockdock-response-time-ms", "0")
            )
            if (
                baseline_status != default.get("status")
                or baseline_body != default.get("body")
                or baseline_headers.get("x-mockdock-scenario-id") != default_id
                or baseline_elapsed_ms >= MINIMUM_DELAY_MS
                or baseline_server_ms >= MINIMUM_DELAY_MS
            ):
                raise AssertionError(
                    "Default response was not immediate: "
                    f"server={baseline_server_ms} ms, client={baseline_elapsed_ms:.0f} ms"
                )
            print(
                "PASS default GET /users is configured at 0 ms and returned in "
                f"{baseline_elapsed_ms:.0f} ms"
            )

            variant = {
                "id": temporary_variant_id,
                "name": "response-delay-preview smoke",
                "status": baseline_status,
                "headers": {"X-Mockdock-Smoke": "response-delay-preview"},
                "body": baseline_body,
                "latency_ms": DELAY_MS,
                "latency_mode": "fixed",
                "latency_min_ms": 0,
                "latency_max_ms": 0,
                "enabled": True,
                "body_type": "json",
            }
            create_status, _, created = request_json(
                f"{base_url}/_mockdock/response-variants",
                "POST",
                {"route_id": ROUTE_ID, "variant": variant},
            )
            if create_status != 201:
                raise AssertionError(
                    f"Could not create delayed response variant: {created!r}"
                )
            variant_created = True

            saved_variants = route_config(base_url).get("variants", [])
            saved = next(
                (
                    item
                    for item in saved_variants
                    if isinstance(item, dict) and item.get("id") == temporary_variant_id
                ),
                None,
            )
            expected_latency = {
                "latency_ms": DELAY_MS,
                "latency_mode": "fixed",
                "latency_min_ms": 0,
                "latency_max_ms": 0,
            }
            if saved is None or any(
                saved.get(key) != value for key, value in expected_latency.items()
            ):
                raise AssertionError(
                    f"Management API did not expose saved delay: {saved!r}"
                )

            started = time.monotonic()
            response_status, response_headers, response_body = request_json(
                f"{base_url}/users",
                headers={"X-Mockdock-Scenario": temporary_variant_id},
            )
            elapsed_ms = (time.monotonic() - started) * 1000
            server_ms = int(response_headers.get("x-mockdock-response-time-ms", "0"))
            if (
                response_status != baseline_status
                or response_body != baseline_body
                or response_headers.get("x-mockdock-smoke") != "response-delay-preview"
                or response_headers.get("x-mockdock-scenario-id") != temporary_variant_id
                or server_ms < MINIMUM_DELAY_MS
                or elapsed_ms < MINIMUM_DELAY_MS
            ):
                raise AssertionError(
                    f"Delayed response did not meet {DELAY_MS} ms configuration: "
                    f"server={server_ms} ms, client={elapsed_ms:.0f} ms"
                )
            print(
                f"PASS management API exposed {DELAY_MS} ms and HTTP response took "
                f"{server_ms} ms server-side, {elapsed_ms:.0f} ms client-side"
            )

            delete_variant(base_url, temporary_variant_id)
            variant_created = False
        finally:
            if variant_created and process.poll() is None:
                try:
                    delete_variant(base_url, temporary_variant_id)
                except (AssertionError, OSError, URLError, json.JSONDecodeError):
                    pass
            stop_server(process)

    print(
        "Response-delay preview smoke check passed. "
        "Temporary service and files were cleaned up."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (
        AssertionError,
        FileNotFoundError,
        json.JSONDecodeError,
        OSError,
        RuntimeError,
        URLError,
    ) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
