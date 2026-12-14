#!/usr/bin/env python3
"""通过真实 CLI 子进程检查 OpenAPI 预览、导入和接口重放。"""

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


def _write_specs(initial_path: Path, import_path: Path) -> None:
    initial_path.write_text(
        """openapi: 3.0.3
info:
  title: 命令行启动冒烟测试
  version: '1.0.0'
paths:
  /health:
    get:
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
    import_path.write_text(
        """openapi: 3.0.3
info:
  title: 网页导入冒烟测试
  version: '1.0.0'
paths:
  /api/books:
    get:
      summary: 获取图书
      responses:
        '200':
          description: 图书列表
          content:
            application/json:
              example:
                items:
                  - title: 原始图书
    post:
      summary: 新增图书
      requestBody:
        required: true
        content:
          application/json:
            example:
              title: 新书
              author: 李四
      responses:
        '201':
          description: 已创建
          content:
            application/json:
              example:
                id: book-002
                title: 新书
                author: 李四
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
    return status, json.loads(response_body.decode("utf-8"))


def _check_import_flow(base_url: str, import_spec_path: Path) -> None:
    page_status, page_body = _request(base_url + "/")
    page = page_body.decode("utf-8")
    if page_status != 200:
        raise AssertionError(f"管理网页返回状态码 {page_status}")
    for marker in ('id="openapi-import-page"', 'id="openapi-preview-button"', 'id="openapi-save-button"'):
        if marker not in page:
            raise AssertionError(f"管理网页缺少 OpenAPI 导入控件：{marker}")

    health_status, health_body = _json_request(base_url + "/health")
    if health_status != 200 or health_body != {"ready": True}:
        raise AssertionError(f"CLI 启动的健康检查接口异常：{health_status}，{health_body!r}")

    preview_status, preview_body = _json_request(
        base_url + "/_mockdock/openapi/preview",
        method="POST",
        payload={
            "spec": import_spec_path.read_text(encoding="utf-8"),
            "filename": import_spec_path.name,
        },
    )
    if preview_status != 200 or not isinstance(preview_body, dict):
        raise AssertionError(f"网页 OpenAPI 预览失败：状态码 {preview_status}，{preview_body!r}")
    routes = preview_body.get("routes")
    if not isinstance(routes, list):
        raise AssertionError("OpenAPI 预览结果中没有路由列表")
    get_route = next(
        (route for route in routes if isinstance(route, dict) and route.get("method") == "GET" and route.get("path") == "/api/books"),
        None,
    )
    post_route = next(
        (route for route in routes if isinstance(route, dict) and route.get("method") == "POST" and route.get("path") == "/api/books"),
        None,
    )
    if get_route is None or post_route is None:
        raise AssertionError("预览结果没有同时生成图书 GET 和 POST 接口")

    edited_response = {"items": [{"title": "网页编辑后的图书"}], "source": "已编辑"}
    get_route["status"] = 202
    get_route["response_example"] = edited_response
    import_status, import_body = _json_request(
        base_url + "/_mockdock/openapi/import",
        method="POST",
        payload={"routes": routes},
    )
    if import_status != 200 or not isinstance(import_body, dict):
        raise AssertionError(f"保存编辑后的接口失败：状态码 {import_status}，{import_body!r}")
    saved_routes = import_body.get("routes")
    if not isinstance(saved_routes, list) or len(saved_routes) != len(routes):
        raise AssertionError(f"导入后保存的接口数量不符：{saved_routes!r}")

    get_status, get_body = _json_request(base_url + "/api/books")
    if get_status != 202 or get_body != edited_response:
        raise AssertionError(f"编辑后的 GET 响应未真实重放：状态码 {get_status}，{get_body!r}")

    post_status, post_body = _json_request(
        base_url + "/api/books",
        method="POST",
        payload={"title": "新书", "author": "李四"},
    )
    expected_post_response = {"id": "book-002", "title": "新书", "author": "李四"}
    if post_status != 201 or post_body != expected_post_response:
        raise AssertionError(f"导入后的 POST 响应异常：状态码 {post_status}，{post_body!r}")


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="mockdock-openapi-import-") as temporary_directory:
        scratch = Path(temporary_directory)
        initial_spec_path = scratch / "service.yaml"
        import_spec_path = scratch / "import.yaml"
        output_path = scratch / "server.log"
        _write_specs(initial_spec_path, import_spec_path)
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
                    str(initial_spec_path),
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
                _check_import_flow(base_url, import_spec_path)
            finally:
                _stop_server(process)
    print("OpenAPI 导入冒烟检查通过：CLI 子进程、网页预览、GET/POST 请求及编辑后响应重放均正常。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, ValueError) as error:
        print(f"OpenAPI 导入冒烟检查失败：{error}", file=sys.stderr)
        raise SystemExit(1)
