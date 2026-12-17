#!/usr/bin/env python3
"""通过本地 Mockdock HTTP 服务验证响应延迟配置。"""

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
EXAMPLE_SPEC = ROOT / "examples" / "openapi.yaml"
ROUTE_ID = "GET /users"
UNCONFIGURED_ROUTE_ID = "GET /api/profile"
INITIAL_DELAY_MS = 220
DELAY_MS = 600
MINIMUM_DELAY_MS = 550
MAXIMUM_UNCONFIGURED_DELAY_MS = 400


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


def response_route(base_url: str, identifier: str) -> dict:
    status, _, payload = request_json(f"{base_url}/_mockdock/response-variants")
    routes = payload.get("routes", []) if isinstance(payload, dict) else []
    route = next((item for item in routes if item.get("id") == identifier), None)
    if status != 200 or route is None:
        raise AssertionError(f"未找到 {identifier} 响应配置：{payload!r}")
    return route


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

            route = response_route(base_url, ROUTE_ID)
            selected_id = route.get("selected")
            selected = next(
                (item for item in route.get("variants", []) if item.get("id") == selected_id),
                None,
            )
            if selected is None or selected.get("latency_ms") != 0:
                raise AssertionError(f"默认响应未保持零延迟：{selected!r}")
            unconfigured_route = response_route(base_url, UNCONFIGURED_ROUTE_ID)
            unconfigured_selected = next(
                item for item in unconfigured_route["variants"]
                if item["id"] == unconfigured_route["selected"]
            )
            if unconfigured_selected.get("latency_ms") != 0:
                raise AssertionError("隔离验证路由的默认延迟不是零")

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
                "headers": {
                    "X-Mockdock-Smoke": "response-latency",
                    "X-Mockdock-Response-Time-Ms": "1",
                },
                "body": baseline_body,
                "latency_ms": INITIAL_DELAY_MS,
                "enabled": True,
            }
            for method, payload, expected_status, expected_delay in (
                ("POST", {"route_id": ROUTE_ID, "variant": variant}, 201, INITIAL_DELAY_MS),
                (
                    "PATCH",
                    {
                        "route_id": ROUTE_ID,
                        "variant_id": variant_id,
                        "variant": {"latency_ms": DELAY_MS},
                    },
                    200,
                    DELAY_MS,
                ),
            ):
                status, _, result = request_json(
                    f"{base_url}/_mockdock/response-variants", method, payload
                )
                if status != expected_status:
                    raise AssertionError(f"{method} 延迟场景失败：{result!r}")
                saved_route = response_route(base_url, ROUTE_ID)
                persisted = json.loads(
                    spec.with_suffix(".response-variants.json").read_text(encoding="utf-8")
                )["routes"][ROUTE_ID]
                for saved in (saved_route, persisted):
                    saved_variant = next(
                        (item for item in saved["variants"] if item["id"] == variant_id),
                        None,
                    )
                    if (
                        saved["selected"] != selected_id
                        or saved_variant is None
                        or saved_variant.get("latency_mode") != "fixed"
                        or saved_variant.get("latency_ms") != expected_delay
                    ):
                        raise AssertionError(f"{method} 后延迟配置未正确保存：{saved!r}")
            print("通过：管理 API 创建和修改延迟后，配置回读与持久化文件一致")

            def check_delayed_response(path, request_headers=None, expected_rule_id=None):
                started = time.monotonic()
                response_status, headers, body = request_json(
                    f"{base_url}{path}", headers=request_headers
                )
                elapsed_ms = (time.monotonic() - started) * 1000
                server_ms = int(headers.get("x-mockdock-response-time-ms", "0"))
                expected_source = "rule" if expected_rule_id is not None else "default"
                if (
                    response_status != baseline_status
                    or body != baseline_body
                    or headers.get("x-mockdock-smoke") != "response-latency"
                    or headers.get("x-mockdock-scenario-id") != variant_id
                    or headers.get("x-mockdock-match-source") != expected_source
                    or headers.get("x-mockdock-matched-rule-id") != expected_rule_id
                    or server_ms < MINIMUM_DELAY_MS
                    or elapsed_ms < MINIMUM_DELAY_MS
                ):
                    raise AssertionError(
                        f"真实响应未符合 {expected_source} 延迟配置：HTTP {response_status}，"
                        f"服务端 {server_ms} 毫秒，客户端 {elapsed_ms:.0f} 毫秒"
                    )
                print(
                    f"通过：{expected_source} 真实 HTTP 响应正确，配置 {DELAY_MS} 毫秒，"
                    f"服务端耗时 {server_ms} 毫秒，客户端耗时 {elapsed_ms:.0f} 毫秒"
                )
                return headers

            select_status, _, selection = request_json(
                f"{base_url}/_mockdock/response-variants/selected",
                "PUT",
                {"route_id": ROUTE_ID, "variant_id": variant_id},
            )
            if select_status != 200:
                raise AssertionError(f"选中延迟场景失败：{selection!r}")
            check_delayed_response("/users")

            rule_id = "smoke-latency-rule"
            match_headers = {"X-Smoke-Mode": "response-latency"}
            rules_status, _, rules = request_json(
                f"{base_url}/_mockdock/request-response-rules",
                "PUT",
                {
                    "route_id": ROUTE_ID,
                    "default_response_id": selected_id,
                    "rules": [{
                        "id": rule_id,
                        "name": "延迟冒烟条件规则",
                        "enabled": True,
                        "response_variant_id": variant_id,
                        "conditions": [
                            {"source": "method", "op": "equals", "value": "GET"},
                            {"source": "query", "key": "mode", "op": "equals", "value": "match"},
                            {"source": "header", "key": "X-Smoke-Mode", "op": "equals", "value": "response-latency"},
                        ],
                    }],
                },
            )
            if rules_status != 200:
                raise AssertionError(f"配置条件匹配规则失败：{rules!r}")
            delayed_headers = check_delayed_response("/users?mode=match", match_headers, rule_id)

            for path, request_headers in (
                ("/users?mode=match", {}),
                ("/users?mode=other", match_headers),
            ):
                status, headers, body = request_json(
                    f"{base_url}{path}", headers=request_headers
                )
                if (
                    status != baseline_status
                    or body != baseline_body
                    or headers.get("x-mockdock-scenario-id") != selected_id
                    or headers.get("x-mockdock-match-source") != "default"
                    or "x-mockdock-matched-rule-id" in headers
                ):
                    raise AssertionError("未满足全部条件的请求未保持原默认响应")
            print("通过：查询参数或请求头不匹配时，仍返回原默认场景")

            status, headers, body = request_json(
                f"{base_url}/api/profile?mode=match", headers=match_headers
            )
            unconfigured_ms = int(headers.get("x-mockdock-response-time-ms", "-1"))
            if (
                status != unconfigured_selected["status"]
                or body != unconfigured_selected["body"]
                or headers.get("x-mockdock-scenario-id") != unconfigured_selected["id"]
                or headers.get("x-mockdock-match-source") != "default"
                or "x-mockdock-matched-rule-id" in headers
                or "x-mockdock-smoke" in headers
                or not 0 <= unconfigured_ms < MAXIMUM_UNCONFIGURED_DELAY_MS
                or response_route(base_url, UNCONFIGURED_ROUTE_ID) != unconfigured_route
            ):
                raise AssertionError(f"未配置延迟的路由发生配置或行为继承：{headers!r}")
            print(f"通过：未配置延迟的 GET /api/profile 保持原响应，服务端耗时 {unconfigured_ms} 毫秒")

            log_status, _, history = request_json(f"{base_url}/_mockdock/request-log")
            delayed_record = next(
                (
                    item for item in history.get("requests", [])
                    if (item.get("matched_rule") or {}).get("id") == rule_id
                ),
                None,
            )
            snapshot = (delayed_record or {}).get("response_details", {})
            snapshot_headers = {
                name.lower(): value for name, value in snapshot.get("headers", {}).items()
            }
            if (
                log_status != 200
                or delayed_record is None
                or delayed_record.get("response", {}).get("id") != variant_id
                or snapshot.get("status") != baseline_status
                or snapshot.get("body") != baseline_body
                or snapshot_headers.get("x-mockdock-response-time-ms")
                != delayed_headers["x-mockdock-response-time-ms"]
            ):
                raise AssertionError(f"请求历史未保存真实响应耗时及响应快照：{delayed_record!r}")
            print("通过：请求历史快照中的真实耗时头与实际 HTTP 响应一致")

            clear_status, _, cleared = request_json(
                f"{base_url}/_mockdock/request-response-rules",
                "PUT",
                {"route_id": ROUTE_ID, "default_response_id": selected_id, "rules": []},
            )
            if clear_status != 200:
                raise AssertionError(f"清理临时条件规则失败：{cleared!r}")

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
    except (AssertionError, FileNotFoundError, OSError, RuntimeError, URLError, ValueError) as error:
        print(f"错误：{error}", file=sys.stderr)
        raise SystemExit(1)
