#!/usr/bin/env python3
"""启动正式 CLI 服务，并通过 HTTP 创建和调用模拟路由。"""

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


def request_json(url: str, method: str = "GET", payload: object | None = None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    try:
        response = urlopen(request, timeout=2)
    except HTTPError as error:
        response = error
    with response:
        body = json.loads(response.read().decode("utf-8"))
        headers = {name.lower(): value for name, value in response.headers.items()}
        return response.status, headers, body


def main() -> int:
    bootstrap = {
        "openapi": "3.0.3",
        "info": {"title": "Mockdock CI smoke", "version": "1.0.0"},
        "paths": {
            "/bootstrap": {
                "get": {
                    "responses": {
                        "200": {
                            "description": "Bootstrap route",
                            "content": {"application/json": {"example": {}}},
                        }
                    }
                }
            }
        },
    }
    expected = {"message": "mock route created through HTTP"}

    with tempfile.TemporaryDirectory(prefix="mockdock-ci-smoke-") as directory:
        spec = Path(directory) / "openapi.json"
        spec.write_text(json.dumps(bootstrap), encoding="utf-8")
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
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
        try:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    output, _ = process.communicate()
                    raise RuntimeError(f"Mockdock exited during startup:\n{output}")
                try:
                    status, _, body = request_json(f"{base_url}/__mockdock/health")
                    if status == 200 and body == {"status": "ok"}:
                        break
                except (OSError, URLError, json.JSONDecodeError):
                    pass
                time.sleep(0.05)
            else:
                raise RuntimeError("Mockdock did not become ready within 10 seconds")

            route = {
                "method": "GET",
                "path": "/api/ci-smoke",
                "summary": "CI HTTP smoke route",
                "request_example": {},
                "request_examples": {"parameters": []},
                "response_example": expected,
                "status": 202,
            }
            status, _, created = request_json(
                f"{base_url}/_mockdock/openapi/import", "POST", {"routes": [route]}
            )
            routes = created.get("routes") if isinstance(created, dict) else None
            if status != 200 or not routes or routes[0].get("path") != route["path"]:
                raise AssertionError(f"Mock route creation failed: {created!r}")
            print("PASS management API created GET /api/ci-smoke")

            status, _, body = request_json(f"{base_url}/api/ci-smoke")
            if status != 202 or body != expected:
                raise AssertionError(f"Unexpected response: status={status}, body={body!r}")
            print("PASS GET /api/ci-smoke returned HTTP 202 and expected JSON")
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=3)
            if process.stdout:
                process.stdout.close()

    print("CI mock response smoke check passed.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, URLError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
