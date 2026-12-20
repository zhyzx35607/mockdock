#!/usr/bin/env python3
"""通过 CLI 和真实 HTTP 验证集合跨进程迁移及重启恢复。"""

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
  title: Stateful collection handoff smoke test
  version: 1.0.0
paths:
  /health:
    get:
      responses:
        '200':
          description: Service is ready
          content:
            application/json:
              example:
                status: ready
"""
COLLECTIONS_PATH = "/_mockdock/stateful-collections"
COLLECTION_PATH = "/api/handoff-books"
INITIAL_RECORDS = [
    {"id": "book-101", "title": "迁移前的图书", "author": "甲"},
    {"id": "book-202", "title": "需要完整保留的图书", "author": "乙"},
]
RUNTIME_RECORD = {"id": "book-303", "title": "运行时新增的图书", "author": "丙"}


def reserve_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def http_json(
    url: str,
    method: str = "GET",
    payload: object | None = None,
) -> tuple[int, Any]:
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
        raw_body = response.read()
        if not raw_body:
            body = None
        else:
            try:
                body = json.loads(raw_body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                raise AssertionError(
                    f"{method} {url} 返回了非 JSON 响应：{raw_body[:200]!r}"
                ) from error
        return response.status, body


def wait_until_ready(process: subprocess.Popen[bytes], base_url: str) -> None:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    last_error: Exception | None = None

    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(
                f"Mockdock 在就绪前退出，进程状态为 {process.returncode}"
            )
        try:
            status, body = http_json(base_url + COLLECTIONS_PATH)
            if status == 200 and isinstance(body, dict):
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


def verify_handoff(source_url: str, destination_url: str) -> None:
    status, source_collection = http_json(
        source_url + COLLECTIONS_PATH,
        "POST",
        {
            "name": "迁移演示图书",
            "base_path": COLLECTION_PATH,
            "id_field": "id",
            "records": INITIAL_RECORDS,
        },
    )
    require_status(status, 201, "在源服务创建集合", source_collection)
    if not isinstance(source_collection, dict) or not isinstance(
        source_collection.get("id"), str
    ):
        raise AssertionError(f"源服务创建集合响应格式错误：{source_collection!r}")
    source_collection_id = source_collection["id"]

    status, created_record = http_json(
        source_url + COLLECTION_PATH, "POST", RUNTIME_RECORD
    )
    require_status(status, 201, "在源服务新增运行时记录", created_record)
    if created_record != RUNTIME_RECORD:
        raise AssertionError(f"源服务新增记录响应不符：{created_record!r}")

    status, before_response = http_json(source_url + COLLECTION_PATH)
    require_status(status, 200, "读取迁移前的集合响应", before_response)
    expected_before_response = INITIAL_RECORDS + [RUNTIME_RECORD]
    if before_response != expected_before_response:
        raise AssertionError(
            f"迁移前响应未包含初始化和运行时记录：{before_response!r}"
        )

    status, source_snapshot = http_json(
        f"{source_url}{COLLECTIONS_PATH}/{source_collection_id}"
    )
    require_status(status, 200, "导出迁移源集合定义", source_snapshot)
    if not isinstance(source_snapshot, dict):
        raise AssertionError(f"源集合快照格式错误：{source_snapshot!r}")
    if source_snapshot.get("records") != before_response:
        raise AssertionError(
            "源集合当前记录与迁移前 HTTP 响应不一致："
            f"{source_snapshot.get('records')!r} != {before_response!r}"
        )

    status, destination_collection = http_json(
        destination_url + COLLECTIONS_PATH,
        "POST",
        {
            "name": source_snapshot["name"],
            "base_path": source_snapshot["base_path"],
            "id_field": source_snapshot["id_field"],
            "records": source_snapshot["records"],
        },
    )
    require_status(status, 201, "将集合导入目标服务", destination_collection)
    if not isinstance(destination_collection, dict):
        raise AssertionError(f"目标服务创建集合响应格式错误：{destination_collection!r}")

    status, after_response = http_json(destination_url + COLLECTION_PATH)
    require_status(status, 200, "读取迁移后的集合响应", after_response)
    if after_response != before_response:
        raise AssertionError(
            "集合迁移前后 HTTP 响应不一致："
            f"迁移前 {before_response!r}，迁移后 {after_response!r}"
        )
    print("通过：目标服务迁移后的 HTTP 响应与源服务迁移前完全一致")

    status, deleted = http_json(
        f"{source_url}{COLLECTIONS_PATH}/{source_collection_id}", "DELETE"
    )
    require_status(status, 200, "从源服务移除已交接集合", deleted)
    status, missing_source_response = http_json(source_url + COLLECTION_PATH)
    require_status(status, 404, "确认源服务已完成切换", missing_source_response)

    status, destination_snapshot = http_json(
        f"{destination_url}{COLLECTIONS_PATH}/{destination_collection['id']}"
    )
    require_status(status, 200, "确认目标服务已保存集合定义", destination_snapshot)
    if not isinstance(destination_snapshot, dict):
        raise AssertionError(f"目标集合快照格式错误：{destination_snapshot!r}")
    if destination_snapshot.get("initial_records") != before_response:
        raise AssertionError(
            "目标服务保存的恢复记录与迁移前响应不一致："
            f"{destination_snapshot.get('initial_records')!r} != {before_response!r}"
        )


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="mockdock-collection-handoff-") as directory:
        temp_dir = Path(directory)
        source_spec = temp_dir / "source" / "openapi.yaml"
        destination_spec = temp_dir / "destination" / "openapi.yaml"
        source_spec.parent.mkdir()
        destination_spec.parent.mkdir()
        source_spec.write_text(SPEC, encoding="utf-8")
        destination_spec.write_text(SPEC, encoding="utf-8")

        source_process: subprocess.Popen[bytes] | None = None
        destination_process: subprocess.Popen[bytes] | None = None
        try:
            source_process, source_url = start_server(source_spec)
            destination_process, destination_url = start_server(destination_spec)
            verify_handoff(source_url, destination_url)

            stop_server(destination_process)
            destination_process = None
            destination_process, restarted_url = start_server(destination_spec)
            status, recovered_response = http_json(restarted_url + COLLECTION_PATH)
            require_status(status, 200, "读取重启恢复后的集合响应", recovered_response)
            expected_recovered_response = INITIAL_RECORDS + [RUNTIME_RECORD]
            if recovered_response != expected_recovered_response:
                raise AssertionError(
                    "目标服务重启后集合响应未恢复："
                    f"{recovered_response!r} != {expected_recovered_response!r}"
                )
            print("通过：目标服务重启后集合定义及 HTTP 响应已恢复")
        except (AssertionError, OSError, RuntimeError, URLError) as error:
            print(f"集合迁移烟测失败：{error}", file=sys.stderr)
            return 1
        finally:
            if destination_process is not None:
                stop_server(destination_process)
            if source_process is not None:
                stop_server(source_process)

    print("集合跨服务迁移与恢复 HTTP 烟测全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
