#!/usr/bin/env python3
"""Run a real-service smoke check for acceptance cases."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen


STARTUP_TIMEOUT_SECONDS = 10


def _write_spec(path: Path) -> None:
    path.write_text(
        json.dumps(
            {
                "openapi": "3.0.3",
                "info": {"title": "Acceptance smoke test", "version": "1.0.0"},
                "paths": {
                    "/api/acceptance-smoke": {
                        "get": {
                            "summary": "Acceptance smoke route",
                            "responses": {
                                "200": {
                                    "description": "Expected response",
                                    "content": {
                                        "application/json": {
                                            "example": {
                                                "ready": True,
                                                "source": "acceptance-smoke",
                                            }
                                        }
                                    },
                                }
                            },
                        }
                    }
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def _write_cases(path: Path) -> list[dict[str, object]]:
    cases: list[dict[str, object]] = [
        {
            "name": "matching-response",
            "request": {"method": "GET", "path": "/api/acceptance-smoke"},
            "expected": {
                "status": 200,
                "body": {"ready": True, "source": "acceptance-smoke"},
            },
        },
        {
            "name": "status-and-field-mismatch",
            "request": {"method": "GET", "path": "/api/acceptance-smoke"},
            "expected": {
                "status": 201,
                "body": {"ready": False, "source": "unexpected"},
            },
        },
    ]
    path.write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
    return cases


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
    raise RuntimeError(f"Mockdock startup timed out:\n{details}")


def _stop_server(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        process.wait()
        return
    process.terminate()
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


def _check_management_api(base_url: str, cases: list[dict[str, object]]) -> None:
    page_status, page_body = _request(base_url + "/")
    page = page_body.decode("utf-8")
    assert page_status == 200, f"Management page returned HTTP {page_status}"
    assert "验收用例" in page, "Management page is missing acceptance-case UI"

    save_status, saved = _json_request(
        base_url + "/_mockdock/acceptance-cases",
        method="PUT",
        payload={"cases": cases},
    )
    assert save_status == 200, f"Saving acceptance cases returned HTTP {save_status}: {saved!r}"
    assert saved == {"cases": cases}, f"Unexpected acceptance-case save response: {saved!r}"

    read_status, result = _json_request(base_url + "/_mockdock/acceptance-cases")
    assert read_status == 200, f"Reading acceptance cases returned HTTP {read_status}: {result!r}"
    assert isinstance(result, dict), f"Unexpected acceptance-case API response: {result!r}"
    saved_cases = result.get("cases")
    assert saved_cases == cases, f"Acceptance-case API did not preserve saved cases: {saved_cases!r}"

    run_status, report = _json_request(
        base_url + "/_mockdock/acceptance-cases/run",
        method="POST",
    )
    assert run_status == 200, f"Running saved acceptance cases returned HTTP {run_status}: {report!r}"
    assert isinstance(report, dict), f"Unexpected acceptance-case run response: {report!r}"
    assert report.get("passed") is False, f"Expected one failing saved case: {report!r}"
    results = report.get("results")
    assert isinstance(results, list) and len(results) == 2, (
        f"Unexpected acceptance-case run results: {results!r}"
    )
    assert [case.get("passed") for case in results] == [True, False], (
        f"Unexpected acceptance-case run outcomes: {results!r}"
    )


def _run_cli(root: Path, case_path: Path, base_url: str, environment: dict[str, str]) -> str:
    command = [
        sys.executable,
        "-m",
        "mockdock",
        "--运行验收用例",
        str(case_path),
        "--目标地址",
        base_url,
    ]
    completed = subprocess.run(
        command,
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
        check=False,
    )
    output = (completed.stdout + completed.stderr).strip()
    assert completed.returncode == 1, (
        f"Expected the mixed acceptance run to exit 1, got {completed.returncode}:\n{output}"
    )
    try:
        report = json.loads(completed.stdout)
    except json.JSONDecodeError as error:
        raise AssertionError(f"CLI did not emit a JSON report:\n{output}") from error
    assert isinstance(report, dict), f"Unexpected CLI report: {report!r}"
    assert report.get("passed") is False, f"Expected a failing CLI report: {report!r}"
    results = report.get("results")
    assert isinstance(results, list) and len(results) == 2, f"Unexpected CLI results: {results!r}"
    passing, failing = results
    assert passing.get("name") == "matching-response" and passing.get("passed") is True, (
        f"CLI did not report the matching case as passing: {passing!r}"
    )
    assert failing.get("name") == "status-and-field-mismatch" and failing.get("passed") is False, (
        f"CLI did not report the mismatching case as failing: {failing!r}"
    )
    actual = failing.get("actual")
    assert isinstance(actual, dict), f"CLI omitted the failing case's actual response: {failing!r}"
    assert actual.get("status") == 200, f"CLI omitted the actual status: {failing!r}"
    assert actual.get("body") == {"ready": True, "source": "acceptance-smoke"}, (
        f"CLI omitted the actual response body: {failing!r}"
    )
    differences = failing.get("differences")
    assert isinstance(differences, list), f"CLI omitted response differences: {failing!r}"
    difference_paths = {difference.get("path") for difference in differences}
    assert {"$.status", "$.body.ready", "$.body.source"} <= difference_paths, (
        f"CLI omitted status or body field differences: {failing!r}"
    )

    print(f"$ {shlex.join(command)}")
    print(output)
    return output


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="mockdock-acceptance-smoke-") as temporary_directory:
        scratch = Path(temporary_directory)
        spec_path = scratch / "acceptance-openapi.json"
        case_path = scratch / "acceptance-cases.json"
        output_path = scratch / "server.log"
        _write_spec(spec_path)
        cases = _write_cases(case_path)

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
                _check_management_api(base_url, cases)
                _run_cli(root, case_path, base_url, environment)
            finally:
                _stop_server(process)

    print("Acceptance cases smoke passed: management UI/API and CLI pass/fail reporting.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        print(f"Acceptance cases smoke failed: {error}", file=sys.stderr)
        raise SystemExit(1)
