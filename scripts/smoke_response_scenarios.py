#!/usr/bin/env python3
"""Start Mockdock and verify named response scenarios over HTTP."""

from __future__ import annotations

import json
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
STARTUP_TIMEOUT_SECONDS = 10


def reserve_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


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
    request = Request(
        url,
        data=data,
        method=method,
        headers=request_headers,
    )
    try:
        response = urlopen(request, timeout=3)
    except HTTPError as error:
        response = error

    with response:
        headers = {name.lower(): value for name, value in response.headers.items()}
        body = json.loads(response.read().decode("utf-8"))
        return response.status, headers, body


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
        except (OSError, URLError, json.JSONDecodeError) as error:
            last_error = error

        time.sleep(0.05)

    stop_server(process)
    raise RuntimeError(
        f"Mockdock did not become ready within {STARTUP_TIMEOUT_SECONDS} seconds. "
        f"Last connection error: {last_error}"
    )


def stop_server(process: subprocess.Popen[str]) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)


def manage_variant(
    base_url: str,
    method: str,
    payload: dict[str, object],
    expected_status: int,
) -> object:
    status, _, body = http_json(
        f"{base_url}/_mockdock/response-variants",
        method,
        payload,
    )
    if status != expected_status:
        raise AssertionError(
            f"Response-variant {method} returned status={status}, body={body!r}"
        )
    return body


def select_variant(base_url: str, variant_id: str) -> None:
    status, _, body = http_json(
        f"{base_url}/_mockdock/response-variants/selected",
        "PUT",
        {"route_id": "GET /users", "variant_id": variant_id},
    )
    if status != 200:
        raise AssertionError(
            f"Selecting response variant {variant_id!r} returned "
            f"status={status}, body={body!r}"
        )


def verify_scenarios(base_url: str) -> None:
    endpoint = f"{base_url}/users"

    route_id = "GET /users"
    success_id = "smoke-success"
    empty_id = "smoke-empty"
    error_id = "smoke-business-error"

    success = {
        "id": success_id,
        "name": "冒烟成功",
        "status": 200,
        "headers": {"X-Scenario-Check": "success"},
        "body": {
            "items": [
                {"id": 101, "name": "林晓"},
                {"id": 102, "name": "陈川"},
            ]
        },
    }
    empty = {
        "id": empty_id,
        "name": "冒烟空结果",
        "status": 200,
        "headers": {"X-Scenario-Check": "empty"},
        "body": {"items": []},
    }
    error = {
        "id": error_id,
        "name": "冒烟业务错误",
        "status": 400,
        "headers": {"X-Error-Code": "USER_QUERY_FAILED"},
        "body": {"code": "USER_QUERY_FAILED", "message": "暂时不可用"},
    }

    for variant in (success, empty, error):
        manage_variant(
            base_url,
            "POST",
            {"route_id": route_id, "variant": variant},
            201,
        )
    print("PASS management API created success, empty, and business-error scenarios")

    edited_error = {
        **error,
        "status": 422,
        "body": {
            "code": "USER_QUERY_FAILED",
            "message": "用户服务暂时不可用",
        },
    }
    manage_variant(
        base_url,
        "PATCH",
        {
            "route_id": route_id,
            "variant_id": error_id,
            "variant": edited_error,
        },
        200,
    )
    print("PASS management API edited business-error scenario to HTTP 422")

    select_variant(base_url, success_id)
    status, headers, body = http_json(endpoint)
    expected_success = {
        "items": [
            {"id": 101, "name": "林晓"},
            {"id": 102, "name": "陈川"},
        ]
    }
    if status != 200 or body != expected_success:
        raise AssertionError(
            f"Selected success scenario returned status={status}, body={body!r}"
        )
    if headers.get("x-mockdock-scenario-id") != success_id:
        raise AssertionError("Selected success scenario was not active for the request")
    if headers.get("x-scenario-check") != "success":
        raise AssertionError("Selected success scenario did not return its configured header")
    print("PASS selected success scenario: HTTP 200 with two users")

    select_variant(base_url, empty_id)
    status, headers, body = http_json(endpoint)
    if status != 200 or body != {"items": []}:
        raise AssertionError(
            f"Empty scenario returned status={status}, body={body!r}"
        )
    if headers.get("x-mockdock-scenario-id") != empty_id:
        raise AssertionError("Selected empty scenario was not active for the request")
    if headers.get("x-scenario-check") != "empty":
        raise AssertionError("Selected empty scenario did not return its configured header")
    print("PASS selected empty scenario: HTTP 200 with an empty result")

    select_variant(base_url, error_id)
    status, headers, body = http_json(endpoint)
    expected_error = {
        "code": "USER_QUERY_FAILED",
        "message": "用户服务暂时不可用",
    }
    if status != 422 or body != expected_error:
        raise AssertionError(
            f"Business-error scenario returned status={status}, body={body!r}"
        )
    if headers.get("x-error-code") != "USER_QUERY_FAILED":
        raise AssertionError(
            "Business-error scenario did not include X-Error-Code: "
            f"{headers.get('x-error-code')!r}"
        )
    print("PASS selected business-error scenario: HTTP 422 with the configured error header")

    status, headers, body = http_json(
        endpoint,
        headers={"X-Mockdock-Scenario": success_id},
    )
    if status != 200 or body != expected_success:
        raise AssertionError(
            f"Scenario header returned status={status}, body={body!r}"
        )
    if headers.get("x-mockdock-scenario-id") != success_id:
        raise AssertionError("X-Mockdock-Scenario did not select the requested scenario")

    status, headers, body = http_json(endpoint)
    if status != 422 or body != expected_error:
        raise AssertionError(
            "Header-based scenario selection changed the saved default: "
            f"status={status}, body={body!r}"
        )
    if headers.get("x-mockdock-scenario-id") != error_id:
        raise AssertionError("The selected business-error scenario was not preserved")
    print("PASS X-Mockdock-Scenario overrides one request without changing the selected default")


def main() -> int:
    if not EXAMPLE_SPEC.is_file():
        raise FileNotFoundError(f"OpenAPI example not found: {EXAMPLE_SPEC}")

    with tempfile.TemporaryDirectory(prefix="mockdock-response-scenarios-") as temp_dir:
        spec_path = Path(temp_dir) / "openapi.yaml"
        spec_path.write_bytes(EXAMPLE_SPEC.read_bytes())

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
            verify_scenarios(base_url)
        finally:
            stop_server(process)
            if process.stdout:
                process.stdout.close()
            if process.stderr:
                process.stderr.close()

    print("Response scenario smoke check passed.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, FileNotFoundError, RuntimeError, URLError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
