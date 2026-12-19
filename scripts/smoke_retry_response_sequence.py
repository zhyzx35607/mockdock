#!/usr/bin/env python3
"""Verify a persisted retry response sequence across two Mockdock processes."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any
from urllib.error import URLError

import smoke_response_sequence as smoke


smoke.BROWSER_SMOKE = (
    smoke.ROOT / "tests" / "browser" / "retry-response-sequence-e2e-smoke.cjs"
)


def assert_saved_sequence(
    base_url: str,
    route_id: str,
    expected_steps: list[dict[str, object]],
) -> None:
    state = smoke.assert_state(
        base_url,
        route_id,
        {
            "configured": True,
            "steps": expected_steps,
            "mode": "hold",
            "current_step": 1,
            "current_repeat": 0,
            "total_requests": 0,
            "completed": False,
            "held": False,
        },
    )
    if state.get("requests_in_step") != 0:
        raise AssertionError(f"Fresh playback state was not reset: {state!r}")


def verify_second_instance(base_url: str, first_base_url: str) -> None:
    retry_route = smoke.RETRY_ROUTE
    payment_route = smoke.PAYMENT_ROUTE
    retry_body = {
        "jobId": "job-482",
        "error": "JOB_SERVICE_UNAVAILABLE",
        "message": "作业状态暂时无法获取，请稍后重试。",
        "retryable": True,
    }
    completed_body = {
        "jobId": "job-482",
        "status": "completed",
        "result": {
            "reportId": "report-731",
            "downloadUrl": "/api/reports/report-731",
        },
    }
    payment_pending = {"status": "processing"}
    payment_settled = {"status": "settled"}
    retry_steps = [
        {"variant_id": "temporarily-unavailable", "repeat": 2},
        {"variant_id": "completed", "repeat": 1},
    ]
    payment_steps = [
        {"variant_id": "payment-processing", "repeat": 1},
        {"variant_id": "payment-settled", "repeat": 1},
    ]

    assert_saved_sequence(base_url, retry_route, retry_steps)
    assert_saved_sequence(base_url, payment_route, payment_steps)
    first_instance_state = {
        "current_step": 1,
        "current_repeat": 1,
        "requests_in_step": 1,
        "total_requests": 1,
        "completed": False,
        "held": False,
    }
    smoke.assert_state(first_base_url, retry_route, first_instance_state)
    smoke.assert_state(
        first_base_url,
        payment_route,
        {"current_step": 1, "total_requests": 0},
    )

    smoke.assert_route_response(
        base_url,
        "/api/jobs/job-482",
        503,
        retry_body,
        "temporarily-unavailable",
        "1",
    )
    smoke.assert_state(
        base_url,
        retry_route,
        {"current_step": 1, "current_repeat": 1, "total_requests": 1},
    )
    smoke.assert_state(first_base_url, retry_route, first_instance_state)

    smoke.assert_route_response(
        base_url,
        "/api/payments/payment-200",
        202,
        payment_pending,
        "payment-processing",
        None,
    )
    smoke.assert_state(
        base_url,
        payment_route,
        {"current_step": 1, "current_repeat": 1, "total_requests": 1},
    )
    smoke.assert_state(
        base_url,
        retry_route,
        {"current_step": 1, "total_requests": 1},
    )
    smoke.assert_state(first_base_url, retry_route, first_instance_state)
    smoke.assert_state(
        first_base_url,
        payment_route,
        {"current_step": 1, "total_requests": 0},
    )

    smoke.assert_route_response(
        base_url,
        "/api/jobs/job-482",
        503,
        retry_body,
        "temporarily-unavailable",
        "1",
    )
    smoke.assert_state(
        base_url,
        retry_route,
        {"current_step": 1, "current_repeat": 2, "total_requests": 2},
    )
    smoke.assert_state(first_base_url, retry_route, first_instance_state)

    smoke.assert_route_response(
        base_url,
        "/api/jobs/job-482",
        200,
        completed_body,
        "completed",
        None,
    )
    smoke.assert_state(
        base_url,
        retry_route,
        {
            "current_step": 2,
            "current_repeat": 1,
            "total_requests": 3,
            "completed": True,
            "held": False,
        },
    )
    smoke.assert_state(first_base_url, retry_route, first_instance_state)

    smoke.assert_route_response(
        base_url,
        "/api/jobs/job-482",
        200,
        completed_body,
        "completed",
        None,
    )
    smoke.assert_state(
        base_url,
        retry_route,
        {
            "current_step": 2,
            "current_repeat": 1,
            "total_requests": 4,
            "completed": True,
            "held": True,
        },
    )
    smoke.assert_state(first_base_url, retry_route, first_instance_state)

    smoke.assert_route_response(
        base_url,
        "/api/payments/payment-200",
        200,
        payment_settled,
        "payment-settled",
        None,
    )
    smoke.assert_state(
        base_url,
        payment_route,
        {
            "current_step": 2,
            "current_repeat": 1,
            "total_requests": 2,
            "completed": True,
        },
    )
    smoke.assert_state(
        base_url,
        retry_route,
        {"current_step": 2, "total_requests": 4, "held": True},
    )
    smoke.assert_state(first_base_url, retry_route, first_instance_state)

    smoke.reset_sequence(base_url, retry_route)
    smoke.assert_state(
        base_url,
        retry_route,
        {"current_step": 1, "current_repeat": 0, "total_requests": 0},
    )
    smoke.assert_state(
        base_url,
        payment_route,
        {"current_step": 2, "total_requests": 2, "completed": True},
    )
    smoke.assert_state(first_base_url, retry_route, first_instance_state)
    smoke.assert_route_response(
        base_url,
        "/api/jobs/job-482",
        503,
        retry_body,
        "temporarily-unavailable",
        "1",
    )
    smoke.assert_state(
        base_url,
        retry_route,
        {"current_step": 1, "current_repeat": 1, "total_requests": 1},
    )
    smoke.assert_state(first_base_url, retry_route, first_instance_state)

    print("PASS: second process loaded the saved two-failure retry sequence")
    print("PASS: 503 → 503 → 200 → held 200 and reset-to-503 verified")
    print("PASS: payment and retry routes advance independently")
    print("PASS: second process playback leaves first process progress unchanged")


def main() -> int:
    artifact_directory = Path(
        tempfile.mkdtemp(
            prefix="mockdock-retry-response-sequence-",
            dir=tempfile.gettempdir(),
        )
    )
    spec_path = artifact_directory / "openapi.yaml"
    first_log_path = artifact_directory / "mockdock-a.log"
    second_log_path = artifact_directory / "mockdock-b.log"
    screenshot_path = artifact_directory / "retry-response-sequence.png"
    first_process: subprocess.Popen[bytes] | None = None
    second_process: subprocess.Popen[bytes] | None = None

    try:
        spec_path.write_text(smoke.RETRY_SPEC, encoding="utf-8")
        node, browser_environment = smoke.prepare_playwright()
        first_process, first_base_url = smoke.start_server(spec_path, first_log_path)
        smoke.prepare_variants_and_companion_sequence(first_base_url)

        smoke.run_browser_smoke(
            node,
            browser_environment,
            first_base_url,
            screenshot_path,
        )

        second_process, second_base_url = smoke.start_server(spec_path, second_log_path)
        verify_second_instance(second_base_url, first_base_url)
    except (
        AssertionError,
        FileNotFoundError,
        OSError,
        RuntimeError,
        subprocess.SubprocessError,
        URLError,
    ) as error:
        print(f"Retry response-sequence smoke failed: {error}", file=sys.stderr)
        for log_path in (first_log_path, second_log_path):
            if log_path.is_file():
                details = log_path.read_text(encoding="utf-8", errors="replace")
                print(f"Mockdock log {log_path}:\n{details}", file=sys.stderr)
        print(f"Artifacts retained at: {artifact_directory}", file=sys.stderr)
        if screenshot_path.is_file():
            print(f"Browser screenshot: {screenshot_path}", file=sys.stderr)
        return 1
    finally:
        if second_process is not None:
            smoke.stop_server(second_process)
        if first_process is not None:
            smoke.stop_server(first_process)

    print(f"Retry response-sequence smoke passed; artifacts: {artifact_directory}")
    print(f"Browser screenshot: {screenshot_path}")
    print(f"Service logs: {first_log_path}, {second_log_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
