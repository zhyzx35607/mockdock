#!/usr/bin/env python3
"""通过本地 Mockdock HTTP 服务验证响应延迟配置。"""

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
MINIMUM_DELAY_MS = 190


def request_json(
    url: str,
    method: str = "GET",
    payload: object | None = None,
    headers: dict[str, str] | None = None,
):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request_headers = dict(headers or {})
    if data is not None:
        request_headers.setdefault("Content-Type", "application/json")
    request = Request(
        url,
        data=data,
        method=method,
        headers=request_headers,
    )
    try:
        response = urlopen(request, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        body = json.loads(response.read().decode("utf-8"))
        headers = {name.lower(): value for name, value in response.headers.items()}
        return response.status, headers, body


def main() -> int:
    if not EXAMPLE_SPEC.is_file():
        raise FileNotFoundError(f"未找到 OpenAPI 示例：{EXAMPLE_SPEC}")

    with tempfile.TemporaryDirectory(prefix="mockdock-response-latency-") as directory:
        spec = Path(directory) / "openapi.yaml"
        shutil.copyfile(EXAMPLE_SPEC, spec)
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
                    raise RuntimeError(f"Mockdock 启动失败：\n{output}")
                try:
                    status, _, _ = request_json(f"{base_url}/__mockdock/openapi")
                    if status == 200:
                        break
                except (OSError, URLError, json.JSONDecodeError):
                    pass
                time.sleep(0.05)
            else:
                raise RuntimeError("Mockdock 未能在 10 秒内启动")

            route_status, _, routes_body = request_json(
                f"{base_url}/_mockdock/response-variants"
            )
            routes = routes_body.get("routes", []) if isinstance(routes_body, dict) else []
            route = next((item for item in routes if item.get("id") == ROUTE_ID), None)
            if route_status != 200 or route is None:
                raise AssertionError(f"未找到 {ROUTE_ID} 响应配置：{routes_body!r}")
            selected_id = route.get("selected")
            selected = next(
                (item for item in route.get("variants", []) if item.get("id") == selected_id),
                None,
            )
            if selected is None or selected.get("latency_ms") != 0:
                raise AssertionError(f"默认响应未保持零延迟：{selected!r}")

            baseline_status, baseline_headers, baseline_body = request_json(
                f"{base_url}/users"
            )
            if (
                baseline_status != selected.get("status")
                or baseline_body != selected.get("body")
                or baseline_headers.get("x-mockdock-scenario-id") != selected_id
            ):
                raise AssertionError("未配置延迟时，HTTP 响应与默认场景不一致")
            print("通过：默认 GET /users 的状态、正文正常，配置延迟为 0 毫秒")

            variant_id = f"smoke-latency-{int(time.time())}"
            variant = {
                "id": variant_id,
                "name": "延迟冒烟场景",
                "status": baseline_status,
                "headers": {"X-Mockdock-Smoke": "response-latency"},
                "body": baseline_body,
                "latency_ms": DELAY_MS,
                "enabled": True,
            }
            create_status, _, created = request_json(
                f"{base_url}/_mockdock/response-variants",
                "POST",
                {"route_id": ROUTE_ID, "variant": variant},
            )
            if create_status != 201:
                raise AssertionError(f"创建延迟场景失败：{created!r}")

            started = time.monotonic()
            response_status, headers, body = request_json(
                f"{base_url}/users", headers={"X-Mockdock-Scenario": variant_id}
            )
            elapsed_ms = (time.monotonic() - started) * 1000
            server_ms = int(headers.get("x-mockdock-response-time-ms", "0"))
            if (
                response_status != baseline_status
                or body != baseline_body
                or headers.get("x-mockdock-smoke") != "response-latency"
                or headers.get("x-mockdock-scenario-id") != variant_id
                or server_ms < MINIMUM_DELAY_MS
                or elapsed_ms < MINIMUM_DELAY_MS
            ):
                raise AssertionError(
                    f"真实响应未符合延迟配置：HTTP {response_status}，"
                    f"服务端 {server_ms} 毫秒，客户端 {elapsed_ms:.0f} 毫秒"
                )
            print(
                f"通过：真实 HTTP 响应正确，配置 {DELAY_MS} 毫秒，"
                f"服务端耗时 {server_ms} 毫秒，客户端耗时 {elapsed_ms:.0f} 毫秒"
            )

            delete_status, _, deleted = request_json(
                f"{base_url}/_mockdock/response-variants",
                "DELETE",
                {"route_id": ROUTE_ID, "variant_id": variant_id},
            )
            if delete_status != 200 or deleted.get("deleted") != variant_id:
                raise AssertionError(f"清理临时延迟场景失败：{deleted!r}")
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

    print("响应延迟端到端冒烟验证通过，临时服务与文件已清理。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, FileNotFoundError, OSError, RuntimeError, URLError) as error:
        print(f"错误：{error}", file=sys.stderr)
        raise SystemExit(1)
