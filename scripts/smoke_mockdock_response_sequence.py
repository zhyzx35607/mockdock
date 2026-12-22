#!/usr/bin/env python3
"""Verify response-sequence playback through Mockdock's CLI, HTTP, and UI."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.error import URLError

import smoke_response_sequence as smoke


def default_health_response(base_url: str) -> tuple[int, str | None, object]:
    status, headers, body = smoke.http_json(f"{base_url}/api/health/us-east")
    smoke.require_status(status, 200, "GET unconfigured health route", body)
    if body != {"status": "ready"}:
        raise AssertionError(f"Default health response was {body!r}")
    match_source = headers.get("x-mockdock-match-source")
    if match_source != "default":
        raise AssertionError(
            "Unconfigured health route did not use its default response: "
            f"{match_source!r}"
        )
    return status, match_source, body


def main() -> int:
    artifact_directory = smoke.create_artifact_directory("mockdock-response-sequence")
    evidence_recorder = smoke.EvidenceRecorder(artifact_directory / "http-sequence.log")
    smoke.set_evidence_recorder(evidence_recorder)
    spec_path: Path
    log_path: Path
    screenshot_path = artifact_directory / "response-sequence.png"
    result_path = artifact_directory / "process-exit-results.txt"
    process: subprocess.Popen[bytes] | None = None
    browser_exit_code: int | None = None
    smoke_exit_code = 1
    failure: Exception | None = None

    with tempfile.TemporaryDirectory(
        prefix="mockdock-response-sequence-", dir=tempfile.gettempdir()
    ) as temporary_directory:
        scratch = Path(temporary_directory)
        spec_path = scratch / "openapi.yaml"
        log_path = scratch / "mockdock.log"
        try:
            spec_path.write_text(smoke.RETRY_SPEC, encoding="utf-8")
            node, browser_environment = smoke.prepare_playwright()
            process, base_url = smoke.start_server(spec_path, log_path)
            default_health_before = default_health_response(base_url)
            smoke.prepare_variants_and_companion_sequence(base_url)

            browser_exit_code = smoke.run_browser_smoke(
                node,
                browser_environment,
                base_url,
                screenshot_path,
            )
            smoke.reset_sequence(base_url, smoke.RETRY_ROUTE)
            smoke.verify_http_sequence(base_url)
            default_health_after = default_health_response(base_url)
            if default_health_after != default_health_before:
                raise AssertionError(
                    "Ordinary health route changed during sequence playback: "
                    f"before={default_health_before!r}, after={default_health_after!r}"
                )
            print("PASS: ordinary health route response stayed unchanged")
            smoke_exit_code = 0
        except (
            AssertionError,
            FileNotFoundError,
            OSError,
            RuntimeError,
            subprocess.SubprocessError,
            URLError,
        ) as error:
            failure = error
            print(f"Mockdock response-sequence smoke failed: {error}", file=sys.stderr)
            if log_path.is_file():
                details = log_path.read_text(encoding="utf-8", errors="replace")
                print(f"Mockdock server log:\n{details}", file=sys.stderr)
            if screenshot_path.is_file():
                print(
                    f"Browser screenshot retained at: {screenshot_path}",
                    file=sys.stderr,
                )
            print(
                f"HTTP sequence evidence retained at: {artifact_directory / 'http-sequence.log'}",
                file=sys.stderr,
            )
            print(f"Artifacts retained at: {artifact_directory}", file=sys.stderr)
        finally:
            if process is not None:
                smoke.stop_server(process)
            if spec_path.is_file():
                shutil.copyfile(spec_path, artifact_directory / "openapi.yaml")
            if log_path.is_file():
                shutil.copyfile(log_path, artifact_directory / "mockdock.log")
            smoke.set_evidence_recorder(None)

    server_exit_code = process.returncode if process is not None else None
    result_lines = [
        f"smoke_exit_code={smoke_exit_code}",
        f"browser_exit_code={browser_exit_code}",
        f"mockdock_server_pid={process.pid if process is not None else 'not-started'}",
        f"mockdock_server_exit_code={server_exit_code}",
    ]
    result_path.write_text("\n".join(result_lines) + "\n", encoding="utf-8")
    print("Process exit results:")
    for line in result_lines:
        print(f"  {line}")
    print(f"Process exit results saved at: {result_path}")
    print(f"Mockdock server log: {artifact_directory / 'mockdock.log'}")

    if failure is not None:
        print(f"Artifacts retained at: {artifact_directory}", file=sys.stderr)
        return smoke_exit_code

    print(f"Response-sequence smoke passed; artifacts: {artifact_directory}")
    return smoke_exit_code


if __name__ == "__main__":
    raise SystemExit(main())
