#!/usr/bin/env python3
"""通过两个独立的 Mockdock 进程验证限流恢复演练。"""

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
RATE_LIMIT_ROUTE_ID = "GET /api/rate-limit-recovery"
RATE_LIMIT_PATH = "/api/rate-limit-recovery"
FIXED_PATH = "/api/fixed"
FIXED_STATUS = 202
FIXED_BODY = {"status": "fixed", "source": "openapi"}
PLAYBACK_CONFLICT_ROUTE_ID = "GET /api/playback-conflict"
PLAYBACK_CONFLICT_PATH = "/api/playback-conflict"
PLAYBACK_CONFLICT_VARIANT_ID = "smoke_playback_conflict"
PLAYBACK_CONFLICT_VARIANT_BODY = {"status": "playback-conflict"}
PLAYBACK_API_PATH = "/_mockdock/ordered-response-playback"
VARIANTS_API_PATH = "/_mockdock/response-variants"
RECOVERY_STEPS = [
    {"variant_id": "__mockdock_rate_limit_429", "repeat": 1},
    {"variant_id": "__mockdock_rate_limit_429", "repeat": 1},
    {"variant_id": "__mockdock_rate_limit_recovered", "repeat": 1},
]
RATE_LIMITED_BODY = {"error": "rate_limited", "message": "请求受限，请稍后重试"}
RECOVERED_BODY = {"ok": True, "message": "请求已恢复"}
STARTUP_TIMEOUT_SECONDS = 10


def create_spec(directory: Path) -> Path:
    """在指定的隔离目录写入演练路由和普通固定响应路由。"""
    document = {
        "openapi": "3.0.3",
        "info": {"title": "Mockdock rate limit recovery smoke", "version": "1.0.0"},
        "paths": {
            RATE_LIMIT_PATH: {
                "get": {
                    "summary": "Rate limit recovery exercise",
                    "responses": {
                        "200": {
                            "description": "Default exercise response",
                            "content": {"application/json": {"example": {"status": "default"}}},
                        }
                    },
                }
            },
            FIXED_PATH: {
                "get": {
                    "summary": "Ordinary fixed response",
                    "responses": {
                        str(FIXED_STATUS): {
                            "description": "Fixed response",
                            "content": {"application/json": {"example": FIXED_BODY}},
                        }
                    },
                }
            },
            PLAYBACK_CONFLICT_PATH: {
                "get": {
                    "summary": "Playback conflict protection response",
                    "responses": {
                        "200": {
                            "description": "Playback conflict response",
                            "content": {"application/json": {"example": {"status": "default"}}},
                        }
                    },
                }
            },
        },
    }
    spec_path = directory / "openapi.json"
    spec_path.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    return spec_path


def reserve_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def request_json(
    url: str,
    method: str = "GET",
    payload: object | None = None,
) -> tuple[int, dict[str, str], Any]:
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    try:
        response = urlopen(request, timeout=3)
    except HTTPError as error:
        response = error

    with response:
        raw_body = response.read()
        headers = {name.lower(): value for name, value in response.headers.items()}
        if not raw_body:
            body = None
        else:
            decoded = raw_body.decode("utf-8")
            try:
                body = json.loads(decoded)
            except json.JSONDecodeError:
                body = decoded
        return response.status, headers, body


def start_server(spec_path: Path) -> tuple[subprocess.Popen[str], str]:
    port = reserve_port()
    base_url = f"http://127.0.0.1:{port}"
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
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        wait_until_ready(process, base_url)
    except BaseException:
        stop_server(process)
        raise
    return process, base_url


def wait_until_ready(process: subprocess.Popen[str], base_url: str) -> None:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    last_error: Exception | None = None

    while time.monotonic() < deadline:
        if process.poll() is not None:
            output, _ = process.communicate()
            raise RuntimeError(f"Mockdock exited before becoming ready.\n{output}")
        try:
            status, _, body = request_json(f"{base_url}/__mockdock/health")
            if status == 200 and body == {"status": "ok"}:
                return
        except (OSError, URLError, json.JSONDecodeError) as error:
            last_error = error
        time.sleep(0.05)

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
    if process.stdout:
        process.stdout.close()


def get_route_state(base_url: str) -> dict[str, Any]:
    status, _, result = request_json(f"{base_url}/_mockdock/rate-limit-recovery")
    if status != 200 or not isinstance(result, dict):
        raise AssertionError(f"读取限流恢复状态失败：HTTP {status}，正文 {result!r}")
    routes = result.get("routes")
    if not isinstance(routes, list):
        raise AssertionError(f"限流恢复状态缺少 routes 列表：{result!r}")
    route = next(
        (item for item in routes if isinstance(item, dict) and item.get("id") == RATE_LIMIT_ROUTE_ID),
        None,
    )
    if route is None:
        raise AssertionError(f"限流恢复状态中未找到 {RATE_LIMIT_ROUTE_ID}：{result!r}")
    return route


def get_playback_state(base_url: str, identifier: str) -> dict[str, Any]:
    status, _, result = request_json(f"{base_url}{PLAYBACK_API_PATH}")
    if status != 200 or not isinstance(result, dict):
        raise AssertionError(f"读取顺序播放状态失败：HTTP {status}，正文 {result!r}")
    routes = result.get("routes")
    if not isinstance(routes, list):
        raise AssertionError(f"顺序播放状态缺少 routes 列表：{result!r}")
    route = next(
        (item for item in routes if isinstance(item, dict) and item.get("id") == identifier),
        None,
    )
    if route is None:
        raise AssertionError(f"顺序播放状态中未找到 {identifier}：{result!r}")
    return route


def configure_playback(
    base_url: str,
    identifier: str,
    steps: list[dict[str, Any]],
    mode: str,
) -> dict[str, Any]:
    status, _, result = request_json(
        f"{base_url}{PLAYBACK_API_PATH}",
        "PUT",
        {"route_id": identifier, "steps": steps, "mode": mode},
    )
    if status != 200 or not isinstance(result, dict):
        raise AssertionError(f"配置顺序播放失败：HTTP {status}，正文 {result!r}")
    return result


def assert_recovery_disabled(route: dict[str, Any]) -> None:
    if route.get("enabled") is not False:
        raise AssertionError(f"非 hold 限流恢复播放不应被识别为已启用：{route!r}")
    if route.get("completed") is not False:
        raise AssertionError(f"未启用的限流恢复演练不应处于完成状态：{route!r}")
    if route.get("total_requests") != 0 or route.get("current_step") != 0:
        raise AssertionError(f"未启用的限流恢复演练不应报告播放进度：{route!r}")


def get_variant(base_url: str, route_id: str, variant_id: str) -> dict[str, Any]:
    status, _, result = request_json(f"{base_url}{VARIANTS_API_PATH}")
    if status != 200 or not isinstance(result, dict):
        raise AssertionError(f"读取响应变体失败：HTTP {status}，正文 {result!r}")
    routes = result.get("routes")
    if not isinstance(routes, list):
        raise AssertionError(f"响应变体状态缺少 routes 列表：{result!r}")
    route = next(
        (item for item in routes if isinstance(item, dict) and item.get("id") == route_id),
        None,
    )
    if route is None or not isinstance(route.get("variants"), list):
        raise AssertionError(f"响应变体列表中未找到路由 {route_id}：{result!r}")
    variant = next(
        (
            item
            for item in route["variants"]
            if isinstance(item, dict) and item.get("id") == variant_id
        ),
        None,
    )
    if variant is None:
        raise AssertionError(f"响应变体列表中未找到 {variant_id}：{route!r}")
    return variant


def assert_steps_and_progress(
    route: dict[str, Any],
    *,
    expected_total_requests: int,
    expected_current_step: int,
    expected_completed: bool,
) -> None:
    if route.get("enabled") is not True:
        raise AssertionError(f"限流恢复路由应处于启用状态：{route!r}")
    steps = route.get("steps")
    if not isinstance(steps, list):
        raise AssertionError(f"限流恢复状态缺少 steps 列表：{route!r}")
    statuses = [step.get("status") for step in steps if isinstance(step, dict)]
    if statuses != [429, 429, 200] or len(statuses) != len(steps):
        raise AssertionError(f"限流恢复步骤应依次为 HTTP 429、429、200，实际为 {steps!r}")
    if route.get("total_requests") != expected_total_requests:
        raise AssertionError(
            f"限流恢复请求进度错误：期望 total_requests={expected_total_requests}，"
            f"实际为 {route.get('total_requests')!r}"
        )
    if route.get("current_step") != expected_current_step:
        raise AssertionError(
            f"限流恢复步骤进度错误：期望 current_step={expected_current_step}，"
            f"实际为 {route.get('current_step')!r}"
        )
    if route.get("completed") is not expected_completed:
        raise AssertionError(
            f"限流恢复 completed 状态错误：期望 {expected_completed}，"
            f"实际为 {route.get('completed')!r}"
        )


def enable_recovery(base_url: str) -> dict[str, Any]:
    status, _, result = request_json(
        f"{base_url}/_mockdock/rate-limit-recovery",
        "POST",
        {"route_id": RATE_LIMIT_ROUTE_ID},
    )
    if status != 200 or not isinstance(result, dict):
        raise AssertionError(f"启用限流恢复演练失败：HTTP {status}，正文 {result!r}")
    if result.get("id") != RATE_LIMIT_ROUTE_ID:
        raise AssertionError(f"启用接口返回了错误路由：{result!r}")
    return result


def reset_recovery(base_url: str) -> dict[str, Any]:
    status, _, result = request_json(
        f"{base_url}/_mockdock/rate-limit-recovery/reset",
        "POST",
        {"route_id": RATE_LIMIT_ROUTE_ID},
    )
    if status != 200 or not isinstance(result, dict):
        raise AssertionError(f"重置限流恢复演练失败：HTTP {status}，正文 {result!r}")
    if result.get("id") != RATE_LIMIT_ROUTE_ID:
        raise AssertionError(f"重置接口返回了错误路由：{result!r}")
    return result


def assert_rate_limited_response(base_url: str, request_number: int) -> Any:
    status, headers, body = request_json(f"{base_url}{RATE_LIMIT_PATH}")
    if status != 429:
        raise AssertionError(
            f"第 {request_number} 次限流请求应返回 HTTP 429，实际 HTTP {status}，正文 {body!r}"
        )
    if headers.get("retry-after") != "1":
        raise AssertionError(
            f"第 {request_number} 次限流响应的 Retry-After 应为 1，"
            f"实际为 {headers.get('retry-after')!r}"
        )
    if body != RATE_LIMITED_BODY:
        raise AssertionError(
            f"第 {request_number} 次限流响应正文错误：期望 {RATE_LIMITED_BODY!r}，"
            f"实际为 {body!r}"
        )
    return body


def assert_fixed_response(base_url: str) -> None:
    status, _, body = request_json(f"{base_url}{FIXED_PATH}")
    if status != FIXED_STATUS or body != FIXED_BODY:
        raise AssertionError(
            f"普通固定路由应返回 HTTP {FIXED_STATUS} 和 {FIXED_BODY!r}，"
            f"实际为 HTTP {status} 和 {body!r}"
        )


def exercise_playback_conflict_protection(base_url: str) -> None:
    variant = {
        "id": PLAYBACK_CONFLICT_VARIANT_ID,
        "name": "Smoke playback conflict variant",
        "status": 200,
        "body": PLAYBACK_CONFLICT_VARIANT_BODY,
        "enabled": True,
    }
    status, _, result = request_json(
        f"{base_url}{VARIANTS_API_PATH}",
        "POST",
        {"route_id": PLAYBACK_CONFLICT_ROUTE_ID, "variant": variant},
    )
    if status != 201 or not isinstance(result, dict):
        raise AssertionError(f"创建冲突保护测试变体失败：HTTP {status}，正文 {result!r}")

    expected_steps = [{"variant_id": PLAYBACK_CONFLICT_VARIANT_ID, "repeat": 1}]
    playback = configure_playback(
        base_url, PLAYBACK_CONFLICT_ROUTE_ID, expected_steps, "hold"
    )
    if playback.get("configured") is not True or playback.get("mode") != "hold":
        raise AssertionError(f"冲突保护测试播放序列配置错误：{playback!r}")

    status, _, result = request_json(
        f"{base_url}{VARIANTS_API_PATH}",
        "PATCH",
        {
            "route_id": PLAYBACK_CONFLICT_ROUTE_ID,
            "variant_id": PLAYBACK_CONFLICT_VARIANT_ID,
            "variant": {"enabled": False},
        },
    )
    if status != 409 or not isinstance(result, dict):
        raise AssertionError(f"停用被播放引用的变体应返回 HTTP 409：HTTP {status}，正文 {result!r}")
    if result.get("error") != "此响应变体仍被顺序播放引用，请先修改播放序列":
        raise AssertionError(f"停用冲突的错误消息不符合预期：{result!r}")
    retained = get_variant(
        base_url, PLAYBACK_CONFLICT_ROUTE_ID, PLAYBACK_CONFLICT_VARIANT_ID
    )
    if retained.get("enabled") is not True or retained.get("body") != PLAYBACK_CONFLICT_VARIANT_BODY:
        raise AssertionError(f"停用冲突后原响应变体应保持不变：{retained!r}")

    status, _, result = request_json(
        f"{base_url}{VARIANTS_API_PATH}",
        "DELETE",
        {
            "route_id": PLAYBACK_CONFLICT_ROUTE_ID,
            "variant_id": PLAYBACK_CONFLICT_VARIANT_ID,
        },
    )
    if status != 409 or not isinstance(result, dict):
        raise AssertionError(f"删除被播放引用的变体应返回 HTTP 409：HTTP {status}，正文 {result!r}")
    if result.get("error") != "此响应变体仍被顺序播放引用，请先修改播放序列":
        raise AssertionError(f"删除冲突的错误消息不符合预期：{result!r}")
    retained = get_variant(
        base_url, PLAYBACK_CONFLICT_ROUTE_ID, PLAYBACK_CONFLICT_VARIANT_ID
    )
    if retained.get("enabled") is not True or retained.get("body") != PLAYBACK_CONFLICT_VARIANT_BODY:
        raise AssertionError(f"删除冲突后原响应变体应保持不变：{retained!r}")
    playback = get_playback_state(base_url, PLAYBACK_CONFLICT_ROUTE_ID)
    if playback.get("steps") != expected_steps or playback.get("mode") != "hold":
        raise AssertionError(f"变体冲突操作不应改变原顺序播放配置：{playback!r}")
    print("PASS playback references prevented disabling or deleting a response variant")


def exercise_first_server(base_url: str) -> None:
    initial = get_route_state(base_url)
    if initial.get("enabled") is not False:
        raise AssertionError(f"演练路由启用前应处于关闭状态：{initial!r}")

    enabled = enable_recovery(base_url)
    assert_steps_and_progress(
        enabled,
        expected_total_requests=0,
        expected_current_step=1,
        expected_completed=False,
    )
    hold_playback = get_playback_state(base_url, RATE_LIMIT_ROUTE_ID)
    if hold_playback.get("mode") != "hold" or hold_playback.get("steps") != RECOVERY_STEPS:
        raise AssertionError(f"限流恢复演练应配置为 hold 播放：{hold_playback!r}")

    loop_playback = configure_playback(
        base_url, RATE_LIMIT_ROUTE_ID, RECOVERY_STEPS, "loop"
    )
    if loop_playback.get("mode") != "loop" or loop_playback.get("steps") != RECOVERY_STEPS:
        raise AssertionError(f"限流恢复回归测试未能配置同序列 loop 播放：{loop_playback!r}")
    loop_recovery = get_route_state(base_url)
    assert_recovery_disabled(loop_recovery)

    hold_playback = configure_playback(
        base_url, RATE_LIMIT_ROUTE_ID, RECOVERY_STEPS, "hold"
    )
    if hold_playback.get("mode") != "hold" or hold_playback.get("steps") != RECOVERY_STEPS:
        raise AssertionError(f"限流恢复回归测试未能恢复 hold 播放：{hold_playback!r}")
    restored_recovery = get_route_state(base_url)
    assert_steps_and_progress(
        restored_recovery,
        expected_total_requests=0,
        expected_current_step=1,
        expected_completed=False,
    )
    print("PASS enabled rate-limit recovery route and verified its three response steps")
    print("PASS recovery detection distinguishes hold playback from the same loop sequence")

    first_body = assert_rate_limited_response(base_url, 1)
    first_state = get_route_state(base_url)
    assert_steps_and_progress(
        first_state,
        expected_total_requests=1,
        expected_current_step=1,
        expected_completed=False,
    )

    second_body = assert_rate_limited_response(base_url, 2)
    if second_body != first_body:
        raise AssertionError(f"连续限流响应正文不一致：{first_body!r} 与 {second_body!r}")
    second_state = get_route_state(base_url)
    assert_steps_and_progress(
        second_state,
        expected_total_requests=2,
        expected_current_step=2,
        expected_completed=False,
    )

    status, _, success_body = request_json(f"{base_url}{RATE_LIMIT_PATH}")
    if status != 200 or success_body != RECOVERED_BODY:
        raise AssertionError(
            f"第三次请求应返回 HTTP 200 和 {RECOVERED_BODY!r}，"
            f"实际 HTTP {status}，正文 {success_body!r}"
        )
    completed = get_route_state(base_url)
    assert_steps_and_progress(
        completed,
        expected_total_requests=3,
        expected_current_step=3,
        expected_completed=True,
    )
    print("PASS real HTTP sequence returned 429, 429, 200 with Retry-After: 1 on both 429s")

    reset = reset_recovery(base_url)
    assert_steps_and_progress(
        reset,
        expected_total_requests=0,
        expected_current_step=1,
        expected_completed=False,
    )
    assert_rate_limited_response(base_url, 1)
    after_reset = get_route_state(base_url)
    assert_steps_and_progress(
        after_reset,
        expected_total_requests=1,
        expected_current_step=1,
        expected_completed=False,
    )
    assert_rate_limited_response(base_url, 2)
    progressed_after_reset = get_route_state(base_url)
    assert_steps_and_progress(
        progressed_after_reset,
        expected_total_requests=2,
        expected_current_step=2,
        expected_completed=False,
    )
    print("PASS reset restored the first 429 response and reset request progress")

    assert_fixed_response(base_url)
    print("PASS ordinary fixed route retained its configured HTTP status and body")

    exercise_playback_conflict_protection(base_url)


def verify_independent_server(base_url: str, first_server_url: str) -> None:
    enabled = enable_recovery(base_url)
    assert_steps_and_progress(
        enabled,
        expected_total_requests=0,
        expected_current_step=1,
        expected_completed=False,
    )
    assert_rate_limited_response(base_url, 1)
    second_state = get_route_state(base_url)
    assert_steps_and_progress(
        second_state,
        expected_total_requests=1,
        expected_current_step=1,
        expected_completed=False,
    )

    first_state = get_route_state(first_server_url)
    assert_steps_and_progress(
        first_state,
        expected_total_requests=2,
        expected_current_step=2,
        expected_completed=False,
    )
    assert_fixed_response(base_url)
    print("PASS a second real service instance maintained independent rate-limit progress")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="mockdock-rate-limit-recovery-") as directory:
        root_dir = Path(directory)
        first_dir = root_dir / "first-instance"
        second_dir = root_dir / "second-instance"
        first_dir.mkdir()
        second_dir.mkdir()
        first_spec = create_spec(first_dir)
        second_spec = create_spec(second_dir)

        processes: list[subprocess.Popen[str]] = []
        try:
            first_process, first_url = start_server(first_spec)
            processes.append(first_process)
            exercise_first_server(first_url)

            second_process, second_url = start_server(second_spec)
            processes.append(second_process)
            verify_independent_server(second_url, first_url)
        finally:
            for process in reversed(processes):
                stop_server(process)

    print("Rate-limit recovery end-to-end smoke check passed.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, FileNotFoundError, OSError, RuntimeError, URLError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
