#!/usr/bin/env python3
"""Switch a running Mockdock's global scenario through its management CLI."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import yaml


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_SPEC = ROOT / "examples" / "scenario_switch" / "openapi.yaml"
STARTUP_TIMEOUT_SECONDS = 15


def http_json(url: str, headers: dict[str, str] | None = None):
    request = Request(url, headers=headers or {})
    try:
        response = urlopen(request, timeout=3)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        return (
            response.status,
            {name.lower(): value for name, value in response.headers.items()},
            json.loads(raw) if raw else None,
        )


def stop_server(process: subprocess.Popen[str]) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)


def wait_until_ready(process: subprocess.Popen[str], log_path: Path) -> str:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        output = log_path.read_text(encoding="utf-8", errors="replace")
        if process.poll() is not None:
            raise RuntimeError(f"Mockdock exited during startup:\n{output}")
        match = re.search(r"http://127\.0\.0\.1:([1-9][0-9]*)", output)
        if match:
            base_url = match.group(0)
            try:
                status, _, _ = http_json(f"{base_url}/_mockdock/scenario")
                if status == 200:
                    return base_url
            except (OSError, URLError, json.JSONDecodeError) as error:
                last_error = error
        time.sleep(0.05)
    raise RuntimeError(
        f"Mockdock did not start within {STARTUP_TIMEOUT_SECONDS} seconds: "
        f"{last_error}\n{log_path.read_text(encoding='utf-8', errors='replace')}"
    )


def manage(base_url: str, environment: dict[str, str], *arguments: str) -> dict:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "mockdock",
            "--管理地址",
            base_url,
            *arguments,
        ],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
    )
    if result.returncode:
        raise RuntimeError(
            f"Management CLI {arguments!r} failed ({result.returncode}):\n"
            f"{result.stdout}\n{result.stderr}"
        )
    state = json.loads(result.stdout)
    if not isinstance(state, dict):
        raise AssertionError(f"Management CLI returned a non-object: {state!r}")
    return state


def read_contract(spec_path: Path):
    document = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
    participants = {}
    unchanged = {}
    for path, path_item in document["paths"].items():
        operation = path_item.get("get")
        if not isinstance(operation, dict):
            continue
        definitions = operation.get("x-mockdock-scenarios", {}).get("scenarios")
        if definitions:
            participants[path] = operation
        else:
            unchanged[path] = operation
    if len(participants) != 2 or not unchanged:
        raise AssertionError(
            "The example must define two scenario-enabled product APIs "
            "and at least one unaffected GET API"
        )
    first_operation = next(iter(participants.values()))
    scenario_ids = list(first_operation["x-mockdock-scenarios"]["scenarios"])
    if len(scenario_ids) != 3:
        raise AssertionError("The example must define exactly three scenarios")
    for path, operation in participants.items():
        if set(operation["x-mockdock-scenarios"]["scenarios"]) != set(scenario_ids):
            raise AssertionError(f"{path} must participate in all three scenarios")
    return participants, unchanged, scenario_ids


def response_definition(operation: dict, scenario: str | None = None) -> dict:
    configuration = operation.get("x-mockdock-scenarios", {})
    selected = scenario if scenario is not None else configuration.get("default")
    definitions = configuration.get("scenarios", {})
    if selected in definitions:
        return definitions[selected]
    responses = operation["responses"]
    status = next(
        code for code in responses if str(code).isdigit() and str(code).startswith("2")
    )
    return {
        "status": int(status),
        "body": responses[status]["content"]["application/json"]["example"],
    }


def assert_response(
    base_url: str,
    path: str,
    expected: dict,
    headers: dict[str, str] | None = None,
) -> None:
    request_path = re.sub(r"\{[^}]+\}", "product-001", path)
    status, actual_headers, body = http_json(base_url + request_path, headers)
    if (status, body) != (int(expected["status"]), expected["body"]):
        raise AssertionError(
            f"GET {path}: expected HTTP {expected['status']} {expected['body']!r}; "
            f"received HTTP {status} {body!r}"
        )
    for name, value in expected.get("headers", {}).items():
        if actual_headers.get(name.lower()) != str(value):
            raise AssertionError(f"GET {path}: configured header {name} was not returned")


def assert_state(state: dict, selected: str | None, participants: dict, scenario_ids: list):
    if "scenario" not in state or state["scenario"] != selected:
        raise AssertionError(f"Expected global scenario {selected!r}, got {state!r}")
    inventory = {entry["id"]: entry for entry in state["scenarios"]}
    expected_routes = {f"GET {path}" for path in participants}
    for scenario_id in scenario_ids:
        entry = inventory.get(scenario_id, {})
        if not entry.get("name") or not expected_routes.issubset(entry.get("routes", [])):
            raise AssertionError(f"Missing scenario or participating routes: {scenario_id!r}")


def verify_scenarios(base_url: str, spec_path: Path, environment: dict[str, str]) -> None:
    participants, unchanged, scenario_ids = read_contract(spec_path)

    def check_state(selected: str | None) -> None:
        status, _, state = http_json(f"{base_url}/_mockdock/scenario")
        if status != 200:
            raise AssertionError(f"Scenario management GET returned HTTP {status}: {state!r}")
        assert_state(state, selected, participants, scenario_ids)

    def check_unchanged() -> None:
        for path, operation in unchanged.items():
            assert_response(base_url, path, response_definition(operation))

    assert_state(
        manage(base_url, environment, "--查看场景"), None, participants, scenario_ids
    )
    check_state(None)
    for path, operation in participants.items():
        assert_response(base_url, path, response_definition(operation))
    check_unchanged()
    print("PASS real CLI startup, scenario inventory, and original HTTP responses")

    for scenario_id in scenario_ids:
        assert_state(
            manage(base_url, environment, "--设置全局场景", scenario_id),
            scenario_id,
            participants,
            scenario_ids,
        )
        check_state(scenario_id)
        for path, operation in participants.items():
            assert_response(base_url, path, response_definition(operation, scenario_id))
        check_unchanged()
        print(f"PASS global {scenario_id}: both product APIs switch; other APIs stay unchanged")

    for path, operation in participants.items():
        assert_response(
            base_url,
            path,
            response_definition(operation, scenario_ids[0]),
            {"X-Mockdock-Scenario": scenario_ids[0]},
        )
        assert_response(
            base_url,
            f"{path}?__scenario={scenario_ids[1]}",
            response_definition(operation, scenario_ids[1]),
        )
        assert_response(base_url, path, response_definition(operation, scenario_ids[-1]))
    check_state(scenario_ids[-1])
    check_unchanged()
    print("PASS request header/query overrides do not change the global selection")

    assert_state(
        manage(base_url, environment, "--清除全局场景"), None, participants, scenario_ids
    )
    check_state(None)
    for path, operation in participants.items():
        assert_response(base_url, path, response_definition(operation))
    check_unchanged()
    print("PASS clearing the global scenario restores each route's original response")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="mockdock-scenario-switch-") as temporary:
        temporary_path = Path(temporary)
        spec_path = temporary_path / "openapi.yaml"
        spec_path.write_bytes(EXAMPLE_SPEC.read_bytes())
        environment = dict(os.environ, TMPDIR=str(temporary_path), PYTHONIOENCODING="utf-8")
        log_path = temporary_path / "server.log"
        with log_path.open("w", encoding="utf-8") as output:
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
                    "0",
                ],
                cwd=ROOT,
                env=environment,
                stdout=output,
                stderr=subprocess.STDOUT,
                text=True,
            )
            try:
                base_url = wait_until_ready(process, log_path)
                print(f"Mockdock ready at {base_url}")
                verify_scenarios(base_url, spec_path, environment)
            finally:
                stop_server(process)
    print("Mockdock scenario-switch smoke check passed.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, KeyError, OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
