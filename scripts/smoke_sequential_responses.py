#!/usr/bin/env python3
"""通过真实 HTTP 请求验证路由级顺序响应播放。"""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
STARTUP_TIMEOUT_SECONDS = 10
REQUEST_TIMEOUT_SECONDS = 3
SPEC = """\
openapi: 3.0.3
info:
  title: 顺序响应烟测
  version: 1.0.0
paths:
  /jobs/{job_id}:
    get:
      responses:
        '200':
          description: 默认任务响应
          content:
            application/json:
              example:
                status: default-job
  /payments/{payment_id}:
    get:
      responses:
        '200':
          description: 默认付款响应
          content:
            application/json:
              example:
                status: default-payment
  /health/{region}:
    get:
      responses:
        '200':
          description: 默认健康检查响应
          content:
            application/json:
              example:
                status: ready
"""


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
                    f"{method} {url} 返回了非 JSON 响应："
                    f"{raw_body[:200]!r}"
                ) from error
        return response.status, response_headers, body


def wait_until_ready(process: subprocess.Popen[bytes], base_url: str) -> None:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    last_error: Exception | None = None

    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(
                f"Mockdock 在就绪前退出，进程状态为 {process.returncode}"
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

    raise RuntimeError(
        f"Mockdock 未能在 {STARTUP_TIMEOUT_SECONDS} 秒内就绪，"
        f"最近一次连接错误：{last_error}"
    )


def start_server(spec_path: Path) -> tuple[subprocess.Popen[bytes], str]:
    port = reserve_port()
    process = subprocess.Popen(
        [
            sys.executable,
            "-u",
            "-m",
            "mockdock",
            "--文档",
            str(spec_path),
            "--主机",
            "127.0.0.1",
            "--端口",
            str(port),
        ],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        wait_until_ready(process, base_url)
    except BaseException:
        stop_server(process)
        raise
    return process, base_url


def run_cli_management(base_url: str, *arguments: str) -> dict[str, Any]:
    command = [
        sys.executable,
        "-m",
        "mockdock",
        "--管理地址",
        base_url,
        *arguments,
    ]
    result = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=REQUEST_TIMEOUT_SECONDS,
        check=False,
    )
    if result.returncode != 0:
        raise AssertionError(
            f"CLI 管理命令失败，退出码 {result.returncode}："
            f"{result.stderr.strip()}"
        )
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise AssertionError(
            f"CLI 管理命令未返回有效 JSON：{result.stdout!r}"
        ) from error
    if not isinstance(payload, dict):
        raise AssertionError(f"CLI 管理命令返回的 JSON 不是对象：{payload!r}")
    return payload


def stop_server(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)


def require_status(
    status: int,
    expected_status: int,
    description: str,
    body: Any,
) -> None:
    if status != expected_status:
        raise AssertionError(
            f"{description}返回 HTTP {status}，预期 HTTP {expected_status}，"
            f"响应为 {body!r}"
        )


def create_variant(
    base_url: str,
    route_id: str,
    variant_id: str,
    status: int,
    body: dict[str, object],
) -> None:
    result_status, _, result = http_json(
        f"{base_url}/_mockdock/response-variants",
        "POST",
        {
            "route_id": route_id,
            "variant": {
                "id": variant_id,
                "name": variant_id,
                "status": status,
                "headers": {},
                "body": body,
            },
        },
    )
    require_status(result_status, 201, f"创建响应变体 {variant_id}", result)
    if not isinstance(result, dict) or result.get("variant", {}).get("id") != variant_id:
        raise AssertionError(f"创建响应变体 {variant_id} 返回了意外内容：{result!r}")


def configure_sequence(
    base_url: str,
    route_id: str,
    steps: list[dict[str, object]],
) -> None:
    status, _, result = http_json(
        f"{base_url}/_mockdock/ordered-response-playback",
        "PUT",
        {"route_id": route_id, "steps": steps, "mode": "hold"},
    )
    require_status(status, 200, f"配置路由 {route_id} 的响应序列", result)
    if not isinstance(result, dict) or not result.get("configured"):
        raise AssertionError(f"路由 {route_id} 的响应序列未保存：{result!r}")


def playback_state(base_url: str, route_id: str) -> dict[str, Any]:
    status, _, result = http_json(
        f"{base_url}/_mockdock/ordered-response-playback"
    )
    require_status(status, 200, "读取响应序列状态", result)
    if not isinstance(result, dict) or not isinstance(result.get("routes"), list):
        raise AssertionError(f"响应序列状态格式错误：{result!r}")
    for route in result["routes"]:
        if isinstance(route, dict) and route.get("id") == route_id:
            return route
    raise AssertionError(f"响应序列状态中未找到路由 {route_id}")


def assert_state(
    base_url: str,
    route_id: str,
    expected: dict[str, object],
) -> dict[str, Any]:
    state = playback_state(base_url, route_id)
    mismatches = {
        key: {"expected": value, "actual": state.get(key)}
        for key, value in expected.items()
        if state.get(key) != value
    }
    if mismatches:
        raise AssertionError(f"路由 {route_id} 状态不符：{mismatches!r}")
    return state


def assert_route_response(
    base_url: str,
    path: str,
    expected_status: int,
    expected_body: dict[str, object],
    expected_variant_id: str,
    expected_match_source: str = "sequence",
) -> None:
    status, headers, body = http_json(f"{base_url}{path}")
    require_status(status, expected_status, f"请求 {path}", body)
    if body != expected_body:
        raise AssertionError(f"请求 {path} 响应体为 {body!r}，预期 {expected_body!r}")
    if headers.get("x-mockdock-scenario-id") != expected_variant_id:
        raise AssertionError(
            f"请求 {path} 响应变体为 "
            f"{headers.get('x-mockdock-scenario-id')!r}，预期 {expected_variant_id!r}"
        )
    if headers.get("x-mockdock-match-source") != expected_match_source:
        raise AssertionError(
            f"请求 {path} 匹配来源为 "
            f"{headers.get('x-mockdock-match-source')!r}，"
            f"预期 {expected_match_source!r}"
        )


def verify_sequential_responses(base_url: str) -> None:
    jobs_route = "GET /jobs/{job_id}"
    payments_route = "GET /payments/{payment_id}"
    health_route = "GET /health/{region}"

    job_failure = {"status": "failed", "reason": "upstream-unavailable"}
    job_success = {"status": "succeeded"}
    payment_waiting = {"status": "processing"}
    payment_success = {"status": "settled"}
    create_variant(base_url, jobs_route, "job-failure", 503, job_failure)
    create_variant(base_url, jobs_route, "job-success", 200, job_success)
    create_variant(base_url, payments_route, "payment-processing", 202, payment_waiting)
    create_variant(base_url, payments_route, "payment-settled", 200, payment_success)

    cli_config = run_cli_management(
        base_url,
        "--配置-顺序播放",
        jobs_route,
        json.dumps(
            {
                "steps": [
                    {"variant_id": "job-failure", "repeat": 1},
                    {"variant_id": "job-success", "repeat": 1},
                ],
                "mode": "hold",
            }
        ),
    )
    if cli_config.get("configured") is not True:
        raise AssertionError(f"CLI 未能配置任务响应序列：{cli_config!r}")
    cli_list = run_cli_management(base_url, "--查看-顺序播放")
    cli_routes = cli_list.get("routes")
    if not isinstance(cli_routes, list) or not any(
        isinstance(route, dict)
        and route.get("id") == jobs_route
        and route.get("configured") is True
        for route in cli_routes
    ):
        raise AssertionError(f"CLI 未能查看已配置的任务响应序列：{cli_list!r}")
    configure_sequence(
        base_url,
        payments_route,
        [
            {"variant_id": "payment-processing", "repeat": 1},
            {"variant_id": "payment-settled", "repeat": 1},
        ],
    )
    assert_state(
        base_url,
        payments_route,
        {"configured": True, "current_step": 1, "total_requests": 0},
    )

    assert_route_response(
        base_url,
        "/jobs/job-100",
        503,
        job_failure,
        "job-failure",
    )
    assert_state(
        base_url,
        jobs_route,
        {
            "current_step": 1,
            "current_repeat": 1,
            "total_requests": 1,
            "completed": False,
        },
    )
    assert_state(
        base_url,
        payments_route,
        {"current_step": 1, "total_requests": 0, "completed": False},
    )
    print("通过：首个请求返回失败响应，且只推进任务路由序列")

    assert_route_response(
        base_url,
        "/jobs/job-100",
        200,
        job_success,
        "job-success",
    )
    assert_state(
        base_url,
        jobs_route,
        {
            "current_step": 2,
            "current_repeat": 1,
            "total_requests": 2,
            "completed": True,
            "held": False,
        },
    )
    assert_route_response(
        base_url,
        "/jobs/job-100",
        200,
        job_success,
        "job-success",
    )
    assert_state(
        base_url,
        jobs_route,
        {
            "current_step": 2,
            "current_repeat": 1,
            "total_requests": 3,
            "completed": True,
            "held": True,
        },
    )
    print("通过：任务序列成功后完成，后续请求保持末步成功响应")

    assert_route_response(
        base_url,
        "/payments/payment-200",
        202,
        payment_waiting,
        "payment-processing",
    )
    assert_state(
        base_url,
        payments_route,
        {"current_step": 1, "total_requests": 1, "completed": False},
    )
    assert_state(
        base_url,
        jobs_route,
        {"current_step": 2, "total_requests": 3, "held": True},
    )
    print("通过：付款路由按自己的序列推进，未改变任务路由进度")

    result = run_cli_management(
        base_url,
        "--复位-顺序播放",
        jobs_route,
    )
    if not isinstance(result, dict) or result.get("current_step") != 1:
        raise AssertionError(f"重置后任务序列未回到第一步：{result!r}")
    if result.get("total_requests") != 0 or result.get("completed"):
        raise AssertionError(f"重置后任务序列进度未清空：{result!r}")
    assert_state(
        base_url,
        payments_route,
        {"current_step": 1, "total_requests": 1, "completed": False},
    )
    assert_route_response(
        base_url,
        "/jobs/job-100",
        503,
        job_failure,
        "job-failure",
    )
    assert_route_response(
        base_url,
        "/jobs/job-100",
        200,
        job_success,
        "job-success",
    )
    assert_state(
        base_url,
        jobs_route,
        {"current_step": 2, "total_requests": 2, "completed": True},
    )
    assert_route_response(
        base_url,
        "/payments/payment-200",
        200,
        payment_success,
        "payment-settled",
    )
    assert_state(
        base_url,
        payments_route,
        {"current_step": 2, "total_requests": 2, "completed": True},
    )
    print("通过：重置后任务序列从失败步重新演练，付款序列保持独立进度")

    status, headers, body = http_json(f"{base_url}/health/eu-west")
    require_status(status, 200, "请求未配置序列的健康检查路由", body)
    if body != {"status": "ready"}:
        raise AssertionError(f"健康检查默认响应错误：{body!r}")
    if headers.get("x-mockdock-match-source") != "default":
        raise AssertionError(
            "未配置序列的健康检查路由未使用默认响应，匹配来源为 "
            f"{headers.get('x-mockdock-match-source')!r}"
        )
    assert_state(
        base_url,
        health_route,
        {"configured": False, "current_step": None, "total_requests": 0},
    )
    print("通过：未配置序列的路由返回 OpenAPI 默认响应且没有播放进度")

    result = run_cli_management(
        base_url,
        "--清除-顺序播放",
        jobs_route,
    )
    if result.get("configured") is not False:
        raise AssertionError(f"CLI 未能清除任务响应序列：{result!r}")
    assert_state(
        base_url,
        jobs_route,
        {"configured": False, "current_step": None, "total_requests": 0},
    )
    assert_route_response(
        base_url,
        "/jobs/job-100",
        200,
        {"status": "default-job"},
        "openapi-default",
        expected_match_source="default",
    )
    print("通过：CLI 清除序列后恢复 OpenAPI 默认响应")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="mockdock-sequential-smoke-") as directory:
        spec_path = Path(directory) / "openapi.yaml"
        spec_path.write_text(SPEC, encoding="utf-8")
        process: subprocess.Popen[bytes] | None = None
        try:
            process, base_url = start_server(spec_path)
            verify_sequential_responses(base_url)
        except (AssertionError, OSError, RuntimeError, URLError) as error:
            print(f"顺序响应烟测失败：{error}", file=sys.stderr)
            return 1
        finally:
            if process is not None:
                stop_server(process)
    print("顺序响应 HTTP 烟测全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
