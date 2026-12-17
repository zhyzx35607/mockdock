#!/usr/bin/env python3
"""使用真实 HTTP 请求验证 JSON 请求体规则和未匹配默认响应。"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen


STARTUP_TIMEOUT_SECONDS = 10


def _write_spec(path: Path) -> None:
    path.write_text(
        """openapi: 3.0.3
info:
  title: 请求体场景冒烟测试
  version: 1.0.0
paths:
  /orders/query:
    post:
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
      responses:
        '200':
          description: 未命中规则时的默认响应
          content:
            application/json:
              schema:
                type: object
              example:
                state: default
                message: 未命中请求体场景，返回默认响应
""",
        encoding="utf-8",
    )


def _wait_for_server(process: subprocess.Popen[bytes], output_path: Path) -> str:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    startup_pattern = re.compile(rb"127\.0\.0\.1:(\d+)/")
    while time.monotonic() < deadline:
        if process.poll() is not None:
            details = output_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"Mockdock 启动前已退出：\n{details}")
        match = startup_pattern.search(output_path.read_bytes())
        if match:
            return f"http://127.0.0.1:{int(match.group(1))}"
        time.sleep(0.05)
    details = output_path.read_text(encoding="utf-8", errors="replace")
    raise RuntimeError(f"等待 Mockdock 启动超时：\n{details}")


def _stop_server(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=3)


def _request_json(
    url: str,
    method: str = "GET",
    payload: object | None = None,
) -> tuple[int, object, object]:
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"} if body is not None else {}
    request = Request(url, data=body, headers=headers, method=method)
    try:
        response = urlopen(request, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        decoded = json.loads(raw.decode("utf-8")) if raw else None
        return response.status, response.headers, decoded


def _check_request_body_scenarios(base_url: str) -> None:
    route_id = "POST /orders/query"
    variants_url = base_url + "/_mockdock/response-variants"
    rules_url = base_url + "/_mockdock/request-response-rules"

    variants = (
        ("paid", "订单已支付", 200, {"state": "paid", "success": True}),
        ("rejected", "订单已拒绝", 409, {"state": "rejected", "success": False}),
    )
    for variant_id, name, status_code, body in variants:
        status, _, result = _request_json(
            variants_url,
            "POST",
            {
                "route_id": route_id,
                "variant": {
                    "id": variant_id,
                    "name": name,
                    "status": status_code,
                    "body": body,
                },
            },
        )
        assert status == 201, f"创建响应场景 {variant_id} 失败：HTTP {status}，{result!r}"

    rules = [
        {
            "id": "paid-order",
            "name": "已支付订单",
            "enabled": True,
            "response_variant_id": "paid",
            "conditions": [
                {"source": "json", "key": "order.status", "op": "equals", "value": "paid"}
            ],
        },
        {
            "id": "rejected-order",
            "name": "已拒绝订单",
            "enabled": True,
            "response_variant_id": "rejected",
            "conditions": [
                {"source": "json", "key": "order.status", "op": "equals", "value": "rejected"}
            ],
        },
    ]
    status, _, result = _request_json(
        rules_url,
        "PUT",
        {"route_id": route_id, "rules": rules, "default_response_id": "default"},
    )
    assert status == 200, f"保存请求体规则失败：HTTP {status}，{result!r}"

    checks = (
        (
            {"order": {"status": "paid"}},
            200,
            {"state": "paid", "success": True},
            "paid-order",
        ),
        (
            {"order": {"status": "rejected"}},
            409,
            {"state": "rejected", "success": False},
            "rejected-order",
        ),
    )
    for body, expected_status, expected_body, rule_id in checks:
        response_status, headers, response_body = _request_json(
            base_url + "/orders/query", "POST", body
        )
        assert (response_status, response_body) == (expected_status, expected_body), (
            f"请求体 {body!r} 的响应错误：HTTP {response_status}，{response_body!r}"
        )
        assert headers.get("X-Mockdock-Match-Source") == "rule", (
            f"请求体 {body!r} 未通过规则命中：{headers.get('X-Mockdock-Match-Source')!r}"
        )
        assert headers.get("X-Mockdock-Matched-Rule-Id") == rule_id, (
            f"请求体 {body!r} 命中规则错误：{headers.get('X-Mockdock-Matched-Rule-Id')!r}"
        )
        print(f"通过：{body!r} -> HTTP {response_status} {response_body!r}")

    unmatched_body = {"order": {"status": "pending"}}
    status, headers, body = _request_json(
        base_url + "/orders/query", "POST", unmatched_body
    )
    expected_default = {
        "state": "default",
        "message": "未命中请求体场景，返回默认响应",
    }
    assert (status, body) == (200, expected_default), (
        f"未匹配请求未返回明确的默认响应：HTTP {status}，{body!r}"
    )
    assert headers.get("X-Mockdock-Match-Source") == "default", (
        f"未匹配请求的来源标记错误：{headers.get('X-Mockdock-Match-Source')!r}"
    )
    assert headers.get("X-Mockdock-Matched-Rule-Id") is None, (
        "未匹配请求不应包含命中规则 ID"
    )
    print(f"通过：{unmatched_body!r} -> HTTP {status} 默认响应 {body!r}")


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="mockdock-request-body-scenarios-") as temporary_directory:
        scratch = Path(temporary_directory)
        spec_path = scratch / "request-body-scenarios-openapi.yaml"
        output_path = scratch / "server.log"
        _write_spec(spec_path)
        environment = os.environ.copy()
        environment["TMPDIR"] = str(scratch)
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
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
                cwd=root,
                env=environment,
                stdout=output,
                stderr=subprocess.STDOUT,
            )
            try:
                base_url = _wait_for_server(process, output_path)
                _check_request_body_scenarios(base_url)
            finally:
                _stop_server(process)
    print("请求体场景冒烟测试通过：两个命中场景及未匹配默认响应均已验证。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, ValueError) as error:
        print(f"请求体场景冒烟测试失败：{error}", file=sys.stderr)
        raise SystemExit(1)
