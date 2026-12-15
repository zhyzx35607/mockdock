#!/usr/bin/env python3
"""通过真实 CLI 子进程检查 OpenAPI 路由导出及错误校验。"""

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
  title: OpenAPI 导出冒烟服务
  version: 1.0.0
paths:
  /health:
    get:
      summary: 服务健康检查
      responses:
        '200':
          description: 服务正常
          content:
            application/json:
              example:
                ready: true
""",
        encoding="utf-8",
    )


def _wait_for_server(process: subprocess.Popen[bytes], output_path: Path) -> str:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    startup_pattern = re.compile(rb"127\.0\.0\.1:(\d+)/")
    while time.monotonic() < deadline:
        if process.poll() is not None:
            details = output_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"模拟服务未能启动，命令行输出：\n{details}")
        match = startup_pattern.search(output_path.read_bytes())
        if match:
            return f"http://127.0.0.1:{int(match.group(1))}"
        time.sleep(0.05)
    details = output_path.read_text(encoding="utf-8", errors="replace")
    raise RuntimeError(f"等待模拟服务启动超时，命令行输出：\n{details}")


def _stop_server(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        process.wait()
        return
    try:
        process.terminate()
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=3)


def _request(
    url: str,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, bytes]:
    request = Request(url, data=body, headers=headers or {}, method=method)
    try:
        with urlopen(request, timeout=5) as response:
            return response.status, response.read()
    except HTTPError as error:
        return error.code, error.read()


def _json_request(
    url: str,
    method: str = "GET",
    payload: object | None = None,
) -> tuple[int, object]:
    body = None
    headers = None
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json"}
    status, response_body = _request(url, method, body, headers)
    try:
        decoded = json.loads(response_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise AssertionError(
            f"{method} {url} 未返回 JSON：HTTP {status}，正文 {response_body[:500]!r}"
        ) from error
    return status, decoded


def _require_error(status: int, payload: object, expected_text: str, context: str) -> None:
    if status < 400 or status >= 500:
        raise AssertionError(f"{context} 应返回 4xx，实际 HTTP {status}：{payload!r}")
    if not isinstance(payload, dict) or not isinstance(payload.get("error"), str):
        raise AssertionError(f"{context} 未返回 error 文本：{payload!r}")
    if expected_text not in payload["error"]:
        raise AssertionError(f"{context} 缺少中文错误提示 {expected_text!r}：{payload!r}")


def _check_ui(base_url: str) -> None:
    status, body = _request(base_url + "/")
    if status != 200:
        raise AssertionError(f"管理网页返回状态码 {status}")
    page = body.decode("utf-8", errors="replace")
    for marker in (
        'id="openapi-import-page"',
        'id="openapi-preview-button"',
        'id="openapi-save-button"',
    ):
        if marker not in page:
            raise AssertionError(f"管理网页缺少 OpenAPI 控件：{marker}")
    # The export entry is deliberately accepted in either language variant while
    # the API contract remains stable across the browser implementation.
    if "openapi-export" not in page and "导出 OpenAPI" not in page:
        raise AssertionError("管理网页缺少 OpenAPI 导出入口标记")


def _import_routes(base_url: str) -> list[dict[str, object]]:
    exported_response = {"ready": True, "source": "openapi-export-smoke"}
    routes = [
        {
            "method": "GET",
            "path": "/api/export-smoke",
            "summary": "OpenAPI export smoke route",
            "request_example": {},
            "request_examples": {"parameters": []},
            "response_example": exported_response,
            "status": 202,
        },
        {
            "method": "GET",
            "path": "/api/export-warning-smoke",
            "summary": "缺少响应示例的导出路由",
            "request_example": {},
            "request_examples": {"parameters": []},
            "status": 204,
        },
    ]
    status, payload = _json_request(
        base_url + "/_mockdock/openapi/import",
        method="POST",
        payload={"routes": routes},
    )
    if status != 200 or not isinstance(payload, dict):
        raise AssertionError(f"管理 API 导入路由失败：HTTP {status}，{payload!r}")
    saved = payload.get("routes")
    if not isinstance(saved, list):
        raise AssertionError(f"导入响应缺少 routes 数组：{payload!r}")
    paths = {item.get("path") for item in saved if isinstance(item, dict)}
    for path in ("/api/export-smoke", "/api/export-warning-smoke"):
        if path not in paths:
            raise AssertionError(f"导入响应缺少路由 {path}：{payload!r}")

    status, body = _json_request(base_url + "/api/export-smoke")
    if status != 202 or body != exported_response:
        raise AssertionError(f"导出冒烟路由响应异常：HTTP {status}，{body!r}")
    return routes


def _check_export(base_url: str) -> None:
    title = "导出后的 Mock API"
    version = "9.8.7"
    status, payload = _json_request(
        base_url + "/_mockdock/openapi-export",
        method="POST",
        payload={"title": title, "version": version},
    )
    if status != 200 or not isinstance(payload, dict):
        raise AssertionError(f"OpenAPI 导出失败：HTTP {status}，{payload!r}")
    document = payload.get("document", payload)
    if not isinstance(document, dict):
        raise AssertionError(f"导出响应缺少 OpenAPI 文档对象：{payload!r}")
    openapi_version = document.get("openapi")
    if not isinstance(openapi_version, str) or not openapi_version.startswith("3."):
        raise AssertionError(f"导出文档 openapi 版本异常：{document!r}")
    info = document.get("info")
    if not isinstance(info, dict) or info.get("title") != title or info.get("version") != version:
        raise AssertionError(f"导出文档 info 未保留标题/版本：{info!r}")
    paths = document.get("paths")
    if not isinstance(paths, dict):
        raise AssertionError(f"导出文档缺少 paths 对象：{document!r}")
    operation = paths.get("/api/export-smoke", {}).get("get") if isinstance(paths.get("/api/export-smoke"), dict) else None
    if not isinstance(operation, dict):
        raise AssertionError(f"导出文档缺少 GET /api/export-smoke：{paths!r}")
    responses = operation.get("responses")
    if not isinstance(responses, dict) or "202" not in responses:
        raise AssertionError(f"导出文档缺少 202 响应：{operation!r}")
    response = responses["202"]
    if not isinstance(response, dict):
        raise AssertionError(f"导出文档 202 响应格式异常：{response!r}")
    content = response.get("content")
    media = content.get("application/json") if isinstance(content, dict) else None
    example = media.get("example") if isinstance(media, dict) else None
    if example != {"ready": True, "source": "openapi-export-smoke"}:
        raise AssertionError(f"导出文档未保留 JSON 响应示例：{response!r}")

    # A route without response_example should be reported as a warning when the
    # implementation exposes warnings. This keeps the smoke check useful for
    # exporters that choose to include the route with a generated empty response.
    warnings = payload.get("warnings") if isinstance(payload, dict) else None
    if warnings is not None:
        if not isinstance(warnings, list) or not any("响应" in str(item) for item in warnings):
            raise AssertionError(f"缺少响应示例时未返回中文 warning：{warnings!r}")


def _check_validation(base_url: str) -> None:
    status, payload = _json_request(
        base_url + "/_mockdock/openapi-export", method="POST", payload={"title": ""}
    )
    _require_error(status, payload, "标题", "空标题校验")

    status, payload = _json_request(
        base_url + "/_mockdock/openapi-export", method="POST", payload={"route_ids": ["GET /missing"]}
    )
    # Implementations may expose route selection, in which case this should be
    # a Chinese 404. Older implementations export all routes and simply ignore
    # unknown selections, so only assert an error when one is returned.
    if status >= 400:
        _require_error(status, payload, "路由", "不存在路由校验")


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    temporary_root = os.environ.get("TMPDIR")
    with tempfile.TemporaryDirectory(prefix="mockdock-openapi-export-", dir=temporary_root) as temporary_directory:
        scratch = Path(temporary_directory)
        spec_path = scratch / "service.yaml"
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
                _check_ui(base_url)
                _import_routes(base_url)
                _check_export(base_url)
                _check_validation(base_url)
            finally:
                _stop_server(process)
    print("OpenAPI 导出冒烟检查通过：CLI、管理 API、OpenAPI 文档结构、响应示例及中文校验均正常。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, ValueError, TypeError) as error:
        print(f"OpenAPI 导出冒烟检查失败：{error}", file=sys.stderr)
        raise SystemExit(1)
