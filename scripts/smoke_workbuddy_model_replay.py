#!/usr/bin/env python3
"""Exercise WorkBuddy model selection, chat replay, and export over real HTTP."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
STARTUP_TIMEOUT_SECONDS = 10
REQUEST_TIMEOUT_SECONDS = 5
CHAT_PATH = "/v1/chat/completions"
MODEL_ID = "workbuddy-local"
ALTERNATE_MODEL_ID = "workbuddy-local-fast"


def _write_fixture(directory: Path) -> Path:
    spec_path = directory / "workbuddy-openapi.yaml"
    spec_path.write_text(
        """openapi: 3.0.3
info:
  title: WorkBuddy replay smoke fixture
  version: 1.0.0
paths:
  /smoke-fixture:
    get:
      responses:
        '200':
          description: Fixture route used only to start Mockdock
""",
        encoding="utf-8",
    )
    return spec_path


def _request(
    url: str,
    method: str = "GET",
    payload: object | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = REQUEST_TIMEOUT_SECONDS,
) -> tuple[int, dict[str, str], bytes]:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request_headers = dict(headers or {})
    if body is not None:
        request_headers.setdefault("Content-Type", "application/json")
    request = Request(url, data=body, method=method, headers=request_headers)
    try:
        response = urlopen(request, timeout=timeout)
    except HTTPError as error:
        response = error
    with response:
        return (
            response.status,
            {name.lower(): value for name, value in response.headers.items()},
            response.read(),
        )


def _json_request(
    url: str,
    method: str = "GET",
    payload: object | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = REQUEST_TIMEOUT_SECONDS,
) -> tuple[int, dict[str, str], object]:
    status, response_headers, raw = _request(url, method, payload, headers, timeout)
    try:
        body = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeError(
            f"{method} {url} returned non-JSON response: {raw[:200]!r}"
        ) from error
    return status, response_headers, body


def _require_status(actual: int, expected: int, operation: str, body: object) -> None:
    if actual != expected:
        raise AssertionError(
            f"{operation} returned HTTP {actual}, expected {expected}: {body!r}"
        )


def _run_cli(base_url: str, *arguments: str) -> subprocess.CompletedProcess[str]:
    command = [
        sys.executable,
        "-m",
        "mockdock",
        "--management-url",
        base_url,
        *arguments,
    ]
    try:
        completed = subprocess.run(
            command,
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
            timeout=20,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f"Mockdock CLI action timed out: {arguments!r}") from error
    if completed.returncode != 0:
        raise RuntimeError(
            f"Mockdock CLI action failed ({arguments!r}): "
            f"{completed.stderr.strip() or completed.stdout.strip()}"
        )
    return completed


def _run_cli_json(base_url: str, *arguments: str) -> object:
    completed = _run_cli(base_url, *arguments)
    try:
        return json.loads(completed.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError(
            f"Mockdock CLI action returned non-JSON output for {arguments!r}: "
            f"{completed.stdout[:200]!r}"
        ) from error


def _wait_for_server(process: subprocess.Popen[bytes], output_path: Path) -> str:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    startup_pattern = re.compile(rb"127\.0\.0\.1:(\d+)/")
    while time.monotonic() < deadline:
        if process.poll() is not None:
            details = output_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"Mockdock exited before startup:\n{details}")
        details = output_path.read_bytes()
        match = startup_pattern.search(details)
        if match:
            base_url = f"http://127.0.0.1:{int(match.group(1))}"
            try:
                status, _, _ = _json_request(
                    base_url + "/__mockdock/openapi", timeout=0.5
                )
            except (OSError, RuntimeError, URLError):
                pass
            else:
                if status == 200:
                    return base_url
        time.sleep(0.05)
    details = output_path.read_text(encoding="utf-8", errors="replace")
    raise RuntimeError(
        f"Mockdock did not start within {STARTUP_TIMEOUT_SECONDS}s:\n{details}"
    )


def _stop_server(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=3)


def _find_model_ids(value: object) -> list[str]:
    model_ids: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "models" and isinstance(item, list):
                for model in item:
                    if isinstance(model, dict):
                        identifier = model.get("id") or model.get("model")
                        if isinstance(identifier, str):
                            model_ids.append(identifier)
            else:
                model_ids.extend(_find_model_ids(item))
    elif isinstance(value, list):
        for item in value:
            model_ids.extend(_find_model_ids(item))
    return model_ids


def _selected_model(value: object) -> object:
    if not isinstance(value, dict):
        return None
    selected = value.get("selected_model", value.get("model"))
    if isinstance(selected, dict):
        return selected.get("id")
    return selected


def _contains_degraded_fallback(value: object) -> bool:
    if isinstance(value, dict):
        if value.get("degraded") is True or value.get("fallback") is True:
            return True
        if any(
            isinstance(value.get(key), str)
            and any(word in value[key].lower() for word in ("degraded", "fallback"))
            for key in ("status", "result", "message", "content")
        ):
            return True
        return any(_contains_degraded_fallback(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_degraded_fallback(item) for item in value)
    return False


def _is_timeout_fallback_replay(row: dict[str, object], marker: str) -> bool:
    request_body = row.get("body")
    return (
        row.get("scenario") == "timeout"
        and row.get("path") == CHAT_PATH
        and _contains_degraded_fallback(row)
        and marker in json.dumps(request_body, ensure_ascii=False)
    )


def _replay_rows(value: object) -> list[dict[str, object]]:
    if isinstance(value, dict):
        for key in ("replays", "items", "records"):
            rows = value.get(key)
            if isinstance(rows, list):
                return [row for row in rows if isinstance(row, dict)]
    if isinstance(value, list):
        return [row for row in value if isinstance(row, dict)]
    raise RuntimeError(f"Replay listing has an unexpected shape: {value!r}")


def _chat_url(base_url: str, query: str = "") -> str:
    return f"{base_url}{CHAT_PATH}?{query}" if query else f"{base_url}{CHAT_PATH}"


def _select(base_url: str, model: str, scenario: str) -> object:
    return _run_cli_json(
        base_url,
        "--workbuddy-model",
        model,
        "--workbuddy-scenario",
        scenario,
    )


def _run_smoke(base_url: str, scratch: Path) -> None:
    catalog = _run_cli_json(base_url, "--list-workbuddy")
    catalog_models = _find_model_ids(catalog)
    if MODEL_ID not in catalog_models or ALTERNATE_MODEL_ID not in catalog_models:
        raise AssertionError(f"WorkBuddy catalog is missing local models: {catalog!r}")
    model_status, _, model_listing = _json_request(base_url + "/v1/models")
    _require_status(model_status, 200, "Listing OpenAI-compatible WorkBuddy models", model_listing)
    if not isinstance(model_listing, dict) or not isinstance(model_listing.get("data"), list):
        raise AssertionError(f"WorkBuddy model listing has an unexpected shape: {model_listing!r}")
    listed_models = {
        model.get("id"): model
        for model in model_listing["data"]
        if isinstance(model, dict)
    }
    for model_id in (MODEL_ID, ALTERNATE_MODEL_ID):
        model = listed_models.get(model_id)
        if model is None or model.get("capabilities", {}).get("chat_completions") is not True:
            raise AssertionError(f"WorkBuddy model capabilities are missing: {model_id!r} {model!r}")
    print("PASS WorkBuddy CLI model catalog")

    selected = _select(base_url, MODEL_ID, "success")
    if _selected_model(selected) != MODEL_ID:
        raise AssertionError(f"WorkBuddy did not select {MODEL_ID!r}: {selected!r}")
    alternate = _select(base_url, ALTERNATE_MODEL_ID, "success")
    if _selected_model(alternate) != ALTERNATE_MODEL_ID:
        raise AssertionError(
            f"WorkBuddy did not switch to {ALTERNATE_MODEL_ID!r}: {alternate!r}"
        )
    _select(base_url, MODEL_ID, "success")
    print("PASS WorkBuddy CLI model switching")

    authorization_secret = "smoke-auth-secret-7f2a"
    cookie_secret = "smoke-cookie-secret-4c9d"
    query_secret = "smoke-query-secret-1b6e"
    chat_payload = {
        "model": MODEL_ID,
        "messages": [{"role": "user", "content": "smoke completion"}],
    }
    status, _, success_body = _json_request(
        _chat_url(base_url, urlencode({"api_key": query_secret})),
        "POST",
        chat_payload,
        {
            "Authorization": f"Bearer {authorization_secret}",
            "Cookie": f"session={cookie_secret}",
        },
    )
    _require_status(status, 200, "WorkBuddy chat completion", success_body)
    if not isinstance(success_body, dict) or not isinstance(
        success_body.get("choices"), list
    ):
        raise AssertionError(f"WorkBuddy returned an invalid chat completion: {success_body!r}")
    print("PASS real chat completion and replay capture")

    _select(base_url, MODEL_ID, "rate_limit")
    status, _, limited_body = _json_request(
        _chat_url(base_url), "POST", chat_payload
    )
    _require_status(status, 429, "WorkBuddy rate-limit scenario", limited_body)
    print("PASS actual HTTP 429")

    _select(base_url, MODEL_ID, "timeout")
    timeout_marker = "timeout replay correlation smoke"
    timeout_payload = {
        **chat_payload,
        "messages": [{"role": "user", "content": timeout_marker}],
    }
    started = time.monotonic()
    timeout_occurred = False
    try:
        _request(_chat_url(base_url), "POST", timeout_payload, timeout=0.15)
    except (TimeoutError, socket.timeout):
        timeout_occurred = True
    except URLError as error:
        timeout_occurred = isinstance(error.reason, (TimeoutError, socket.timeout))
    elapsed = time.monotonic() - started
    if not timeout_occurred:
        raise AssertionError("WorkBuddy timeout scenario unexpectedly completed")
    if elapsed >= 1.0:
        raise AssertionError(f"Client timeout took unexpectedly long: {elapsed:.3f}s")
    print("PASS client timeout before delayed fallback")

    replay_url = base_url + "/_mockdock/workbuddy/replays"
    deadline = time.monotonic() + 5
    rows: list[dict[str, object]] = []
    while time.monotonic() < deadline:
        listing_status, _, listing = _json_request(replay_url)
        _require_status(listing_status, 200, "Listing WorkBuddy replays", listing)
        rows = _replay_rows(listing)
        if any(_is_timeout_fallback_replay(row, timeout_marker) for row in rows):
            break
        time.sleep(0.05)
    if not rows:
        raise AssertionError("No WorkBuddy replay records were listed")
    if not any(_is_timeout_fallback_replay(row, timeout_marker) for row in rows):
        raise AssertionError(
            "Replay listing did not contain the fallback for the timed-out chat: "
            f"{rows!r}"
        )
    print("PASS degraded fallback appears in replay listing")

    export_path = scratch / "workbuddy-replays-export.json"
    _run_cli(base_url, "--export-workbuddy-replays", str(export_path))
    try:
        exported = json.loads(export_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeError("WorkBuddy CLI export did not produce readable JSON") from error
    export_text = export_path.read_text(encoding="utf-8")
    for secret in (authorization_secret, cookie_secret, query_secret):
        if secret in export_text:
            raise AssertionError(f"Sensitive replay value was exported: {secret!r}")
    if not _replay_rows(exported):
        raise AssertionError(f"Exported replay file contains no records: {exported!r}")
    print("PASS sanitized CLI replay export and exported-file read")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="mockdock-workbuddy-replay-") as temporary:
        scratch = Path(temporary)
        fixture_directory = scratch / "fixture"
        fixture_directory.mkdir()
        spec_path = _write_fixture(fixture_directory)
        output_path = scratch / "server.log"
        environment = os.environ.copy()
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        environment["TMPDIR"] = str(scratch)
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
                base_url = _wait_for_server(process, output_path)
                _run_smoke(base_url, scratch)
            finally:
                _stop_server(process)
    print("WorkBuddy model/replay smoke passed.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, ValueError) as error:
        print(f"WorkBuddy model/replay smoke failed: {error}", file=sys.stderr)
        raise SystemExit(1)
