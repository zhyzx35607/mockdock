#!/usr/bin/env python3
"""Verify response-sequence playback through Mockdock's CLI, HTTP, and UI."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.error import URLError

import smoke_response_sequence as smoke


BROWSER_TIMEOUT_SECONDS = 90


def run_browser_smoke(
    node: str,
    environment: dict[str, str],
    base_url: str,
    screenshot_path: Path,
) -> int:
    screenshot_paths = {
        "configuration": screenshot_path.with_name(
            f"{screenshot_path.stem}-saved-configuration.png"
        ),
        "progress": screenshot_path.with_name(
            f"{screenshot_path.stem}-request-progress.png"
        ),
        "reset": screenshot_path.with_name(f"{screenshot_path.stem}-reset.png"),
    }
    browser_environment = environment.copy()
    browser_environment["MOCKDOCK_BASE_URL"] = base_url
    browser_environment["MOCKDOCK_SCREENSHOT"] = str(screenshot_path)
    browser_environment["MOCKDOCK_CONFIGURATION_SCREENSHOT"] = str(
        screenshot_paths["configuration"]
    )
    browser_environment["MOCKDOCK_PROGRESS_SCREENSHOT"] = str(
        screenshot_paths["progress"]
    )
    browser_environment["MOCKDOCK_RESET_SCREENSHOT"] = str(screenshot_paths["reset"])

    result = subprocess.run(
        [node, str(smoke.BROWSER_SMOKE)],
        cwd=smoke.BROWSER_SMOKE.parent,
        env=browser_environment,
        capture_output=True,
        text=True,
        timeout=BROWSER_TIMEOUT_SECONDS,
        check=False,
    )
    print(f"Browser response-sequence smoke exit code: {result.returncode}")
    if result.returncode != 0:
        details = "\n".join(
            part for part in (result.stdout.strip(), result.stderr.strip()) if part
        )
        raise RuntimeError(f"Browser response-sequence smoke failed:\n{details}")
    if result.stdout.strip():
        print(result.stdout.strip())

    missing_screenshots = [
        str(path)
        for path in (screenshot_path, *screenshot_paths.values())
        if not path.is_file()
    ]
    if missing_screenshots:
        raise AssertionError(
            "Browser smoke succeeded without writing screenshots: "
            + ", ".join(missing_screenshots)
        )
    for stage, path in screenshot_paths.items():
        print(f"Browser screenshot ({stage}): {path}")
    print(f"Browser screenshot (complete run): {screenshot_path}")
    return result.returncode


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
    artifact_directory = Path(
        tempfile.mkdtemp(
            prefix="mockdock-response-sequence-",
            dir=tempfile.gettempdir(),
        )
    )
    spec_path = artifact_directory / "openapi.yaml"
    log_path = artifact_directory / "mockdock.log"
    screenshot_path = artifact_directory / "response-sequence.png"
    result_path = artifact_directory / "process-exit-results.txt"
    process: subprocess.Popen[bytes] | None = None
    browser_exit_code: int | None = None
    smoke_exit_code = 1
    failure: Exception | None = None

    try:
        spec_path.write_text(smoke.RETRY_SPEC, encoding="utf-8")
        node, browser_environment = smoke.prepare_playwright()
        process, base_url = smoke.start_server(spec_path, log_path)
        default_health_before = default_health_response(base_url)
        smoke.prepare_variants_and_companion_sequence(base_url)

        browser_exit_code = run_browser_smoke(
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
        print(f"Artifacts retained at: {artifact_directory}", file=sys.stderr)
    finally:
        if process is not None:
            smoke.stop_server(process)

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
    print(f"Mockdock server log: {log_path}")

    if failure is not None:
        if screenshot_path.is_file():
            print(f"Browser screenshot retained at: {screenshot_path}", file=sys.stderr)
        print(f"Artifacts retained at: {artifact_directory}", file=sys.stderr)
        return smoke_exit_code

    print(f"Response-sequence smoke passed; artifacts: {artifact_directory}")
    return smoke_exit_code


if __name__ == "__main__":
    raise SystemExit(main())
