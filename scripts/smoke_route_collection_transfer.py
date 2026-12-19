#!/usr/bin/env python3
"""通过两个真实 Mockdock 服务检查路由集合导出与导入。"""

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


ROOT = Path(__file__).resolve().parents[1]
STARTUP_TIMEOUT_SECONDS = 10
ROUTE_PATH = "/api/route-collection-transfer"
EXPECTED_RESPONSE = {"message": "跨服务路由导入成功", "source": "smoke"}


def _write_spec(path: Path, route_path: str, response: object) -> None:
    document = {
        "openapi": "3.0.3",
        "info": {"title": "路由集合迁移冒烟服务", "version": "1.0.0"},
        "paths": {
            route_path: {
                "get": {
                    "summary": "路由集合迁移冒烟路由",
                    "responses": {
                        "202": {
                            "description": "迁移成功",
                            "content": {"application/json": {"example": response}},
                        }
                    },
                }
            }
        },
    }
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")


def _wait_for_server(process: subprocess.Popen[bytes], output_path: Path) -> str:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    startup_pattern = re.compile(rb"127\.0\.0\.1:(\d+)/")
    while time.monotonic() < deadline:
        if process.poll() is not None:
            details = output_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"Mockdock 服务未能启动，命令行输出：\n{details}")
        match = startup_pattern.search(output_path.read_bytes())
        if match:
            return f"http://127.0.0.1:{int(match.group(1))}"
        time.sleep(0.05)
    details = output_path.read_text(encoding="utf-8", errors="replace")
    raise RuntimeError(f"等待 Mockdock 服务启动超时，命令行输出：\n{details}")


def _start_server(
    spec_path: Path, output_path: Path, temporary_directory: Path
) -> tuple[subprocess.Popen[bytes], str]:
    environment = os.environ.copy()
    environment["TMPDIR"] = str(temporary_directory)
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
            cwd=ROOT,
            env=environment,
            stdout=output,
            stderr=subprocess.STDOUT,
        )
    try:
        return process, _wait_for_server(process, output_path)
    except BaseException:
        _stop_server(process)
        raise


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


def _json_request(
    url: str, method: str = "GET", payload: object | None = None
) -> tuple[int, object]:
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"} if body is not None else {}
    request = Request(url, data=body, headers=headers, method=method)
    try:
        response = urlopen(request, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        try:
            decoded = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise AssertionError(
                f"{method} {url} 未返回有效 JSON：HTTP {response.status}，正文 {raw[:500]!r}"
            ) from error
        return response.status, decoded


def _transfer(source_url: str, destination_url: str) -> None:
    source_status, source_response = _json_request(source_url + ROUTE_PATH)
    if source_status != 202 or source_response != EXPECTED_RESPONSE:
        raise AssertionError(
            f"源服务路由响应异常：HTTP {source_status}，{source_response!r}"
        )

    destination_marker = {"destination": True}
    marker_status, marker_response = _json_request(
        destination_url + "/api/destination-marker"
    )
    if marker_status != 202 or marker_response != destination_marker:
        raise AssertionError(
            f"目标服务初始路由响应异常：HTTP {marker_status}，{marker_response!r}"
        )

    export_status, bundle = _json_request(
        source_url + "/_mockdock/route-collection/export"
    )
    if export_status != 200 or not isinstance(bundle, dict):
        raise AssertionError(f"导出路由集合失败：HTTP {export_status}，{bundle!r}")

    import_status, result = _json_request(
        destination_url + "/_mockdock/route-collection/import",
        method="POST",
        payload=bundle,
    )
    if import_status != 200 or not isinstance(result, dict):
        raise AssertionError(f"导入路由集合失败：HTTP {import_status}，{result!r}")
    imported = result.get("imported")
    routes = result.get("routes")
    if isinstance(imported, bool) or not isinstance(imported, int) or imported < 1:
        raise AssertionError(f"导入响应的 imported 数量异常：{result!r}")
    if not isinstance(routes, list) or not any(
        isinstance(route, dict)
        and route.get("method") == "GET"
        and route.get("path") == ROUTE_PATH
        for route in routes
    ):
        raise AssertionError(f"导入响应的 routes 未包含目标路由：{result!r}")

    response_status, response_body = _json_request(destination_url + ROUTE_PATH)
    if response_status != 202 or response_body != EXPECTED_RESPONSE:
        raise AssertionError(
            f"目标服务导入路由响应异常：HTTP {response_status}，{response_body!r}"
        )

    marker_status, marker_response = _json_request(
        destination_url + "/api/destination-marker"
    )
    if marker_status != 202 or marker_response != destination_marker:
        raise AssertionError(
            f"导入后目标服务原有路由异常：HTTP {marker_status}，{marker_response!r}"
        )


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="mockdock-route-collection-transfer-") as directory:
        temporary_directory = Path(directory)
        source_spec = temporary_directory / "source-openapi.json"
        destination_spec = temporary_directory / "destination-openapi.json"
        _write_spec(source_spec, ROUTE_PATH, EXPECTED_RESPONSE)
        _write_spec(destination_spec, "/api/destination-marker", {"destination": True})

        processes: list[subprocess.Popen[bytes]] = []
        try:
            source_process, source_url = _start_server(
                source_spec, temporary_directory / "source-server.log", temporary_directory
            )
            processes.append(source_process)
            destination_process, destination_url = _start_server(
                destination_spec,
                temporary_directory / "destination-server.log",
                temporary_directory,
            )
            processes.append(destination_process)
            _transfer(source_url, destination_url)
        finally:
            for process in reversed(processes):
                _stop_server(process)

    print("路由集合迁移冒烟检查通过：真实 HTTP 导出、导入及目标路由响应均正常。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, ValueError) as error:
        print(f"路由集合迁移冒烟检查失败：{error}", file=sys.stderr)
        raise SystemExit(1)
