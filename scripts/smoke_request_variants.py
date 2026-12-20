#!/usr/bin/env python3
"""Verify query/header response variants against a real Mockdock process."""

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
ROUTE_ID = "GET /api/request-variants"


def _write_spec(path: Path) -> None:
    path.write_text(
        """openapi: 3.0.3
info:
  title: Request variants smoke test
  version: 1.0.0
paths:
  /api/request-variants:
    get:
      responses:
        '200':
          description: Default response when no rule matches
          content:
            application/json:
              example:
                state: default
""",
        encoding="utf-8",
    )


def _request_json(
    url: str,
    method: str = "GET",
    payload: object | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], object]:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request_headers = dict(headers or {})
    if body is not None:
        request_headers.setdefault("Content-Type", "application/json")
    request = Request(url, data=body, headers=request_headers, method=method)
    try:
        response = urlopen(request, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        decoded = json.loads(raw.decode("utf-8")) if raw else None
        return (
            response.status,
            {name.lower(): value for name, value in response.headers.items()},
            decoded,
        )


def _wait_for_server(process: subprocess.Popen[bytes], output_path: Path) -> str:
    startup_pattern = re.compile(rb"127\.0\.0\.1:(\d+)/")
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if process.poll() is not None:
            details = output_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"Mockdock exited before startup:\n{details}")
        match = startup_pattern.search(output_path.read_bytes())
        if match:
            return f"http://127.0.0.1:{int(match.group(1))}"
        time.sleep(0.05)
    details = output_path.read_text(encoding="utf-8", errors="replace")
    raise RuntimeError(f"Mockdock startup timed out:\n{details}")


def _stop_server(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=3)


def _create_variant(
    base_url: str, variant_id: str, status_code: int, body: dict[str, str]
) -> None:
    status, _, result = _request_json(
        base_url + "/_mockdock/response-variants",
        "POST",
        {
            "route_id": ROUTE_ID,
            "variant": {
                "id": variant_id,
                "name": variant_id,
                "status": status_code,
                "headers": {"X-Selected-Variant": variant_id},
                "body": body,
            },
        },
    )
    assert status == 201, f"创建响应变体失败：HTTP {status}，{result!r}"


def _check_response(
    base_url: str,
    target: str,
    headers: dict[str, str],
    expected_status: int,
    expected_body: dict[str, str],
    expected_variant: str | None,
) -> None:
    status, response_headers, body = _request_json(
        base_url + target, headers=headers
    )
    assert (status, body) == (expected_status, expected_body), (
        f"请求 {target} 返回 HTTP {status} 和 {body!r}，"
        f"预期 HTTP {expected_status} 和 {expected_body!r}"
    )
    actual_variant = response_headers.get("x-selected-variant")
    assert actual_variant == expected_variant, (
        f"请求 {target} 选择的响应变体为 {actual_variant!r}，"
        f"预期 {expected_variant!r}"
    )
    print("请求变体实测：" + json.dumps({
        "请求": f"GET {target}",
        "条件请求头": {"X-Plan": headers["X-Plan"]} if "X-Plan" in headers else {},
        "状态码": status,
        "响应": body,
        "命中变体": actual_variant,
    }, ensure_ascii=False))


def _check_variants(base_url: str) -> None:
    _create_variant(base_url, "query-match", 201, {"state": "query"})
    _create_variant(base_url, "header-match", 202, {"state": "header"})
    rules = [
        {
            "id": "query-mode",
            "name": "查询参数匹配",
            "enabled": True,
            "response_variant_id": "query-match",
            "conditions": [
                {"source": "query", "key": "mode", "op": "equals", "value": "fast"}
            ],
        },
        {
            "id": "gold-plan",
            "name": "请求头匹配",
            "enabled": True,
            "response_variant_id": "header-match",
            "conditions": [
                {"source": "header", "key": "X-Plan", "op": "equals", "value": "gold"}
            ],
        },
    ]
    status, _, result = _request_json(
        base_url + "/_mockdock/request-response-rules",
        "PUT",
        {"route_id": ROUTE_ID, "rules": rules, "default_response_id": "default"},
    )
    assert status == 200, f"保存请求规则失败：HTTP {status}，{result!r}"

    _check_response(
        base_url,
        "/api/request-variants?mode=fast",
        {},
        201,
        {"state": "query"},
        "query-match",
    )
    _check_response(
        base_url,
        "/api/request-variants",
        {"X-Plan": "gold"},
        202,
        {"state": "header"},
        "header-match",
    )
    _check_response(
        base_url,
        "/api/request-variants?mode=slow",
        {"X-Plan": "silver"},
        200,
        {"state": "default"},
        None,
    )
    _check_response(
        base_url,
        "/api/request-variants",
        {},
        200,
        {"state": "default"},
        None,
    )


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="mockdock-request-variants-") as directory:
        scratch = Path(directory)
        spec_path = scratch / "request-variants-openapi.yaml"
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
            _check_variants(base_url)
        finally:
            _stop_server(process)
    print("请求变体冒烟验证通过：查询参数、请求头匹配及默认响应。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, ValueError) as error:
        print(f"请求变体冒烟验证失败：{error}", file=sys.stderr)
        raise SystemExit(1)
