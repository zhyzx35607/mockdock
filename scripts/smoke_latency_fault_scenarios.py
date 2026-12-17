#!/usr/bin/env python3
"""Verify editable latency and error responses over real HTTP."""

from __future__ import annotations

import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_SPEC = ROOT / "examples" / "openapi.yaml"
STARTUP_TIMEOUT_SECONDS = 10
LATENCY_MS = 180


def http_request(
    url: str,
    method: str = "GET",
    payload: object | None = None,
    timeout: float = 5,
) -> tuple[int, dict[str, str], bytes]:
    data = (
        None
        if payload is None
        else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    )
    headers = {"Content-Type": "application/json"} if data is not None else {}
    request = Request(url, data=data, method=method, headers=headers)
    try:
        response = urlopen(request, timeout=timeout)
    except HTTPError as error:
        response = error
    with response:
        response_headers = {
            name.lower(): value for name, value in response.headers.items()
        }
        return response.status, response_headers, response.read()


def http_json(
    url: str,
    method: str = "GET",
    payload: object | None = None,
) -> tuple[int, dict[str, str], object]:
    status, headers, raw_body = http_request(url, method, payload)
    try:
        body = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeError(
            f"{method} {url} returned non-JSON body: {raw_body[:200]!r}"
        ) from error
    return status, headers, body


def require_status(
    actual: int,
    expected: int,
    operation: str,
    body: object,
) -> None:
    if actual != expected:
        raise AssertionError(
            f"{operation} returned status={actual}, expected={expected}, body={body!r}"
        )


def reserve_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def stop_server(process: subprocess.Popen[str]) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)


def wait_until_ready(process: subprocess.Popen[str], base_url: str) -> None:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    last_error: Exception | None = None

    while time.monotonic() < deadline:
        if process.poll() is not None:
            stdout, stderr = process.communicate()
            raise RuntimeError(
                "Mockdock exited before it became ready.\n"
                f"stdout:\n{stdout}\nstderr:\n{stderr}"
            )
        try:
            status, _, _ = http_json(f"{base_url}/__mockdock/openapi")
            if status == 200:
                return
        except (OSError, RuntimeError, URLError) as error:
            last_error = error
        time.sleep(0.05)

    raise RuntimeError(
        f"Mockdock did not become ready within {STARTUP_TIMEOUT_SECONDS} seconds. "
        f"Last connection error: {last_error}"
    )


def load_response_routes(base_url: str) -> list[dict[str, object]]:
    status, _, body = http_json(f"{base_url}/_mockdock/response-variants")
    require_status(status, 200, "Listing response variants", body)
    if not isinstance(body, dict) or not isinstance(body.get("routes"), list):
        raise RuntimeError(f"Response-variant API returned an unexpected body: {body!r}")
    return [route for route in body["routes"] if isinstance(route, dict)]


def choose_route(routes: list[dict[str, object]]) -> dict[str, object]:
    candidates = []
    for route in routes:
        path = route.get("path")
        identifier = route.get("id")
        variants = route.get("variants")
        selected = route.get("selected")
        if (
            route.get("method") != "GET"
            or not isinstance(path, str)
            or not path.startswith("/")
            or "{" in path
            or "}" in path
            or identifier != f"GET {path}"
            or not isinstance(variants, list)
        ):
            continue
        default = next(
            (
                variant
                for variant in variants
                if isinstance(variant, dict) and variant.get("id") == selected
            ),
            None,
        )
        if (
            default is None
            or not default.get("enabled")
            or not isinstance(default.get("status"), int)
            or not 200 <= default["status"] < 300
        ):
            continue
        candidates.append(route)

    if not candidates:
        raise RuntimeError(
            "No simple GET route with a selected 2xx response was found; "
            "configure a simple GET route with a selected 2xx response."
        )
    return next((route for route in candidates if route.get("path") == "/users"), candidates[0])


def choose_unaffected_route(
    routes: list[dict[str, object]], excluded_route_id: str
) -> dict[str, object]:
    for route in routes:
        path = route.get("path")
        identifier = route.get("id")
        variants = route.get("variants")
        selected = route.get("selected")
        if (
            identifier == excluded_route_id
            or route.get("method") != "GET"
            or not isinstance(path, str)
            or not path.startswith("/")
            or "{" in path
            or "}" in path
            or identifier != f"GET {path}"
            or not isinstance(variants, list)
        ):
            continue
        default = next(
            (
                variant
                for variant in variants
                if isinstance(variant, dict) and variant.get("id") == selected
            ),
            None,
        )
        if (
            default is not None
            and default.get("enabled")
            and isinstance(default.get("status"), int)
            and 200 <= default["status"] < 300
            and default.get("latency_ms", 0) == 0
        ):
            return route

    raise RuntimeError(
        "No second simple GET route with a selected 2xx response and zero latency "
        "was found; configure one to verify route isolation."
    )


def manage_variant(
    base_url: str,
    method: str,
    payload: dict[str, object],
    expected_status: int,
) -> object:
    status, _, body = http_json(
        f"{base_url}/_mockdock/response-variants", method, payload
    )
    require_status(status, expected_status, f"Response-variant {method}", body)
    return body


def select_variant(base_url: str, route_id: str, variant_id: str) -> None:
    status, _, body = http_json(
        f"{base_url}/_mockdock/response-variants/selected",
        "PUT",
        {"route_id": route_id, "variant_id": variant_id},
    )
    require_status(status, 200, f"Selecting response variant {variant_id!r}", body)


def smoke_test(base_url: str) -> None:
    routes = load_response_routes(base_url)
    route = choose_route(routes)
    unaffected_route = choose_unaffected_route(routes, str(route["id"]))
    route_id = str(route["id"])
    route_path = str(route["path"])
    original_selected = str(route["selected"])
    endpoint = f"{base_url}{quote(route_path, safe='/') }"
    unaffected_route_id = str(unaffected_route["id"])
    unaffected_endpoint = f"{base_url}{quote(str(unaffected_route['path']), safe='/')}"
    original_status, _, original_body = http_request(endpoint)
    if not 200 <= original_status < 300:
        raise AssertionError(
            f"Initial {route_id} response was not successful: "
            f"status={original_status}, body={original_body[:200]!r}"
        )
    print(f"PASS baseline {route_id}: HTTP {original_status}")

    unaffected_status, unaffected_headers, unaffected_body = http_request(
        unaffected_endpoint
    )
    if not 200 <= unaffected_status < 300:
        raise AssertionError(
            f"Initial {unaffected_route_id} response was not successful: "
            f"status={unaffected_status}, body={unaffected_body[:200]!r}"
        )
    unaffected_selected = str(unaffected_route["selected"])
    if unquote(unaffected_headers.get("x-mockdock-scenario-id", "")) != unaffected_selected:
        raise AssertionError(
            f"Initial {unaffected_route_id} response did not use its selected scenario"
        )
    unaffected_server_ms = int(
        unaffected_headers.get("x-mockdock-response-time-ms", "0")
    )
    print(f"PASS baseline {unaffected_route_id}: HTTP {unaffected_status}")

    variant_id = f"smoke-latency-fault-{uuid.uuid4().hex[:12]}"
    expected_body = {
        "error": "SMOKE_UPSTREAM_UNAVAILABLE",
        "message": "temporary latency-fault smoke response",
    }
    variant = {
        "id": variant_id,
        "name": "Latency and fault smoke check",
        "status": 503,
        "headers": {"X-Mockdock-Smoke": "latency-fault"},
        "body": expected_body,
        "body_type": "json",
        "latency_ms": LATENCY_MS,
        "enabled": True,
    }

    operation_error: Exception | None = None
    created = False
    try:
        created_body = manage_variant(
            base_url,
            "POST",
            {"route_id": route_id, "variant": variant},
            201,
        )
        created = True
        if not isinstance(created_body, dict) or created_body.get("variant", {}).get("id") != variant_id:
            raise AssertionError(f"Created response variant was unexpected: {created_body!r}")
        print(f"PASS management API created temporary response variant for {route_id}")

        select_variant(base_url, route_id, variant_id)
        isolated_status, isolated_headers, isolated_body = http_request(
            unaffected_endpoint
        )
        isolated_server_ms = int(
            isolated_headers.get("x-mockdock-response-time-ms", "0")
        )
        if (
            isolated_status != unaffected_status
            or isolated_body != unaffected_body
            or unquote(isolated_headers.get("x-mockdock-scenario-id", ""))
            != unaffected_selected
            or isolated_server_ms >= LATENCY_MS - 25
            or isolated_server_ms - unaffected_server_ms >= LATENCY_MS - 25
        ):
            raise AssertionError(
                f"Fault configuration affected unrelated route {unaffected_route_id}: "
                f"status={isolated_status}, expected={unaffected_status}, "
                f"server latency={isolated_server_ms}ms, "
                f"baseline={unaffected_server_ms}ms"
            )
        print(
            f"PASS route isolation {unaffected_route_id}: HTTP {isolated_status}, "
            f"original scenario and {isolated_server_ms}ms latency"
        )

        started = time.monotonic()
        status, headers, raw_body = http_request(endpoint)
        elapsed_ms = (time.monotonic() - started) * 1000
        try:
            body = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise AssertionError(f"Fault response was not JSON: {raw_body!r}") from error
        require_status(status, 503, "Selected latency-fault response", body)
        if body != expected_body:
            raise AssertionError(f"Fault response body mismatch: {body!r}")
        if headers.get("x-mockdock-smoke") != "latency-fault":
            raise AssertionError("Fault response did not include its configured header")
        if unquote(headers.get("x-mockdock-scenario-id", "")) != variant_id:
            raise AssertionError("The temporary response variant was not active")
        server_elapsed_ms = int(headers.get("x-mockdock-response-time-ms", "0"))
        minimum_elapsed_ms = LATENCY_MS - 25
        if server_elapsed_ms < minimum_elapsed_ms or elapsed_ms < minimum_elapsed_ms:
            raise AssertionError(
                "Configured latency was not observed: "
                f"server={server_elapsed_ms}ms, client={elapsed_ms:.0f}ms, "
                f"expected at least {minimum_elapsed_ms}ms"
            )
        print(
            "PASS real HTTP response: HTTP 503, configured JSON body, "
            f"and {server_elapsed_ms}ms server latency"
        )
    except Exception as error:
        operation_error = error

    cleanup_errors = []
    try:
        select_variant(base_url, route_id, original_selected)
        print(f"PASS restored original selected response {original_selected!r}")
    except Exception as error:
        cleanup_errors.append(f"could not restore selected response: {error}")

    try:
        deleted = manage_variant(
            base_url,
            "DELETE",
            {"route_id": route_id, "variant_id": variant_id},
            200 if created else 404,
        )
        if created and (not isinstance(deleted, dict) or deleted.get("deleted") != variant_id):
            raise AssertionError(f"Delete response was unexpected: {deleted!r}")
        if created:
            print("PASS removed temporary response variant")
    except Exception as error:
        cleanup_errors.append(f"could not remove temporary response variant: {error}")

    try:
        select_variant(base_url, route_id, original_selected)
    except Exception as error:
        cleanup_errors.append(f"could not confirm original selected response: {error}")

    if operation_error is not None or cleanup_errors:
        details = []
        if operation_error is not None:
            details.append(str(operation_error))
        details.extend(cleanup_errors)
        raise RuntimeError("; ".join(details)) from operation_error

    restored_routes = load_response_routes(base_url)
    restored = next((item for item in restored_routes if item.get("id") == route_id), None)
    if restored is None or restored.get("selected") != original_selected:
        raise AssertionError("Original selected response was not restored")
    if any(
        isinstance(item, dict) and item.get("id") == variant_id
        for item in restored.get("variants", [])
    ):
        raise AssertionError("Temporary response variant remains after cleanup")

    status, headers, body = http_request(endpoint)
    if status != original_status:
        raise AssertionError(
            f"Restored {route_id} returned status={status}, expected {original_status}"
        )
    if body != original_body:
        raise AssertionError(
            f"Restored {route_id} body differs from baseline: {body[:200]!r}"
        )
    if unquote(headers.get("x-mockdock-scenario-id", "")) != original_selected:
        raise AssertionError("Restored request did not use the original selected response")
    print(f"PASS restored default {route_id}: HTTP {status} with original body")


def run_local_subprocess() -> None:
    if not EXAMPLE_SPEC.is_file():
        raise FileNotFoundError(f"OpenAPI example not found: {EXAMPLE_SPEC}")

    with tempfile.TemporaryDirectory(prefix="mockdock-latency-fault-") as temp_dir:
        spec_path = Path(temp_dir) / "openapi.yaml"
        shutil.copyfile(EXAMPLE_SPEC, spec_path)
        port = reserve_port()
        base_url = f"http://127.0.0.1:{port}"
        command = [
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
        ]
        process = subprocess.Popen(
            command,
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            wait_until_ready(process, base_url)
            print(f"Mockdock ready at {base_url}")
            smoke_test(base_url)
        finally:
            stop_server(process)
            if process.stdout:
                process.stdout.close()
            if process.stderr:
                process.stderr.close()


def main() -> int:
    run_local_subprocess()
    print("Latency and fault scenario smoke check passed.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, FileNotFoundError, RuntimeError, URLError, OSError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
