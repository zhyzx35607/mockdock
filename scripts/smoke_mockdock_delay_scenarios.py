#!/usr/bin/env python3
"""启动真实 Mockdock 服务并验证导入的慢响应场景。"""

from __future__ import annotations

import json
import os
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
EXAMPLE_DIR = ROOT / "examples" / "delay_scenarios"
SPEC_SOURCE = EXAMPLE_DIR / "delay-scenarios.yaml"
VARIANTS_SOURCE = EXAMPLE_DIR / "delay-scenarios.response-variants.json"
ROUTE_ID = "GET /api/report"
STARTUP_TIMEOUT_SECONDS = 10


def reserve_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def http_json(url: str, timeout: float = 5) -> tuple[int, dict[str, str], object]:
    try:
        response = urlopen(Request(url), timeout=timeout)
    except HTTPError as error:
        response = error

    with response:
        headers = {name.lower(): value for name, value in response.headers.items()}
        body = json.loads(response.read().decode("utf-8"))
        return response.status, headers, body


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
            output, _ = process.communicate()
            raise RuntimeError(f"Mockdock 启动失败：\n{output}")
        try:
            status, _, _ = http_json(f"{base_url}/__mockdock/openapi")
            if status == 200:
                return
        except (OSError, URLError, json.JSONDecodeError) as error:
            last_error = error
        time.sleep(0.05)

    raise RuntimeError(f"Mockdock 未能在 10 秒内启动：{last_error}")


def load_route(base_url: str) -> dict:
    status, _, payload = http_json(f"{base_url}/_mockdock/response-variants")
    routes = payload.get("routes", []) if isinstance(payload, dict) else []
    route = next((item for item in routes if item.get("id") == ROUTE_ID), None)
    if status != 200 or route is None:
        raise AssertionError(f"未导入慢响应路由：HTTP {status}，{payload!r}")
    return route


def verify_response(
    base_url: str,
    scenario: str | None,
    expected_delay_ms: int,
) -> float:
    url = f"{base_url}/api/report"
    if scenario is not None:
        url += f"?__scenario={scenario}"

    started = time.monotonic()
    status, headers, body = http_json(url, timeout=expected_delay_ms / 1000 + 5)
    elapsed_ms = (time.monotonic() - started) * 1000
    expected_scenario = scenario or "slow"
    expected_body = {"scenario": expected_scenario, "message": "报告已生成"}
    server_ms = int(headers.get("x-mockdock-response-time-ms", "0"))

    if (
        status != 200
        or body != expected_body
        or headers.get("x-mockdock-scenario-id") != expected_scenario
        or server_ms < expected_delay_ms
        or elapsed_ms < expected_delay_ms
    ):
        raise AssertionError(
            f"{expected_scenario} 响应不符合预期：HTTP {status}，正文 {body!r}，"
            f"服务端 {server_ms} 毫秒，客户端 {elapsed_ms:.0f} 毫秒"
        )

    print(
        f"通过：{expected_scenario} 场景正文正确，配置 {expected_delay_ms} 毫秒，"
        f"服务端 {server_ms} 毫秒，客户端 {elapsed_ms:.0f} 毫秒"
    )
    return elapsed_ms


def main() -> int:
    if not SPEC_SOURCE.is_file() or not VARIANTS_SOURCE.is_file():
        raise FileNotFoundError("慢响应 OpenAPI 示例或响应场景配置不存在")

    with tempfile.TemporaryDirectory(
        prefix="mockdock-delay-scenarios-",
        dir=os.environ.get("TMPDIR"),
    ) as directory:
        temporary_dir = Path(directory)
        spec = temporary_dir / SPEC_SOURCE.name
        shutil.copyfile(SPEC_SOURCE, spec)
        shutil.copyfile(VARIANTS_SOURCE, temporary_dir / VARIANTS_SOURCE.name)

        port = reserve_port()
        base_url = f"http://127.0.0.1:{port}"
        environment = os.environ.copy()
        environment["TMPDIR"] = directory
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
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
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

        try:
            wait_until_ready(process, base_url)
            route = load_route(base_url)
            variants = {item["id"]: item for item in route.get("variants", [])}
            expected_delays = {"instant": 0, "slow": 1200, "very-slow": 3000}
            if route.get("selected") != "slow":
                raise AssertionError(f"默认场景不是 slow：{route.get('selected')!r}")
            if {
                name: variants.get(name, {}).get("latency_ms")
                for name in expected_delays
            } != expected_delays:
                raise AssertionError(f"导入的场景延迟不正确：{variants!r}")
            print("通过：OpenAPI 路由和 sidecar 中的三个场景延迟已导入")

            verify_response(base_url, None, expected_delays["slow"])
            instant_elapsed_ms = verify_response(
                base_url, "instant", expected_delays["instant"]
            )
            if instant_elapsed_ms >= 1000:
                raise AssertionError(
                    f"instant 对照场景响应过慢：{instant_elapsed_ms:.0f} 毫秒"
                )
            verify_response(base_url, "very-slow", expected_delays["very-slow"])
        finally:
            stop_server(process)
            if process.stdout is not None:
                process.stdout.close()

    print("通过：真实 HTTP 慢响应冒烟验证完成")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
