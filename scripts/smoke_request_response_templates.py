#!/usr/bin/env python3
"""Exercise request-driven response templates through the running HTTP server."""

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

SPEC = """\
openapi: 3.0.3
info:
  title: Response template smoke test
  version: 1.0.0
paths:
  /health:
    get:
      responses:
        '200':
          description: Server is ready
          content:
            application/json:
              example:
                ok: true
"""


def _wait_for_server(process: subprocess.Popen[bytes], output_path: Path) -> str:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    startup_pattern = re.compile(rb"127\.0\.0\.1:(\d+)/")
    while time.monotonic() < deadline:
        if process.poll() is not None:
            details = output_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"Mockdock exited before startup:\n{details}")
        match = startup_pattern.search(output_path.read_bytes())
        if match:
            return f"http://127.0.0.1:{int(match.group(1))}"
        time.sleep(0.05)
    details = output_path.read_text(encoding="utf-8", errors="replace")
    raise RuntimeError(f"Timed out waiting for Mockdock startup:\n{details}")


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
        decoded = json.loads(raw.decode("utf-8")) if raw else None
        return response.status, decoded


def _check_response_templates(base_url: str) -> None:
    route = {"method": "POST", "path": "/users/{name}"}
    status, created = _request_json(base_url + "/_mockdock/routes", "POST", route)
    assert status == 201, f"Route creation failed: HTTP {status}, {created!r}"

    template = {
        "user": "{{path.name}}",
        "locale": "{{query.locale}}",
        "first_name": "{{json.profile.first_name}}",
        "nickname": "{{json.profile.nickname}}",
    }
    status, configured = _request_json(
        base_url + "/_mockdock/response-templates",
        "PUT",
        {"route_id": "POST /users/{name}", "template": template},
    )
    assert status == 200, f"Template configuration failed: HTTP {status}, {configured!r}"

    requests = (
        (
            "/users/Ada?locale=zh-CN",
            {"profile": {"first_name": "艾达"}},
            {
                "user": "Ada",
                "locale": "zh-CN",
                "first_name": "艾达",
                "nickname": "[missing request field: json.profile.nickname]",
            },
        ),
        (
            "/users/Grace?locale=ja-JP",
            {"profile": {"first_name": "グレース", "nickname": "Amazing"}},
            {
                "user": "Grace",
                "locale": "ja-JP",
                "first_name": "グレース",
                "nickname": "Amazing",
            },
        ),
    )
    for path, body, expected in requests:
        status, actual = _request_json(
            base_url + path,
            "POST",
            body,
        )
        assert status == 200 and actual == expected, (
            f"Unexpected response for {path}: HTTP {status}, {actual!r}"
        )
        print(f"Passed: POST {path} -> {actual!r}")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="mockdock-response-templates-") as temporary_directory:
        scratch = Path(temporary_directory)
        spec_path = scratch / "openapi.yaml"
        output_path = scratch / "server.log"
        spec_path.write_text(SPEC, encoding="utf-8")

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
                cwd=ROOT,
                env=environment,
                stdout=output,
                stderr=subprocess.STDOUT,
            )
            try:
                _check_response_templates(_wait_for_server(process, output_path))
            finally:
                _stop_server(process)

    print("Request response template smoke test passed.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, ValueError) as error:
        print(f"Request response template smoke test failed: {error}", file=sys.stderr)
        raise SystemExit(1)
