#!/usr/bin/env python3
"""Run a real-HTTP smoke check for request history visibility and replay."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlencode

from smoke_request_edit_replay import (
    REDACTED_VALUE,
    _find_request,
    _replay,
    _request,
    _request_log,
    _stop_server,
    _wait_for_server,
    _write_spec,
)


def _check_management_page(base_url: str) -> None:
    status, response = _request(base_url + "/")
    page = response.decode("utf-8")
    assert status == 200, f"Management page returned HTTP {status}"
    for marker in (
        'id="request-log-tab"',
        'id="request-log-page"',
        'id="request-log-list"',
        'id="request-log-status-filter"',
        "查询参数",
        "request.query",
        'id="clear-request-log"',
    ):
        assert marker in page, f"Request history page is missing {marker!r}"


def _check_query_visibility(base_url: str) -> dict[str, object]:
    requests = _request_log(base_url)
    source_request = next(
        (
            request
            for request in requests
            if request.get("path") == "/api/request-edit-replay/source"
        ),
        None,
    )
    assert isinstance(source_request, dict), (
        f"Source request is missing from request history: {requests!r}"
    )
    assert source_request.get("query") == {
        "origin": ["source"],
        "tag": ["first", "second"],
        "token": REDACTED_VALUE,
    }, f"Request history did not expose the source query: {source_request!r}"
    return source_request


def _check_history_replay(base_url: str) -> None:
    source_query = urlencode(
        [
            ("origin", "source"),
            ("tag", "first"),
            ("tag", "second"),
            ("token", "source-query-secret"),
        ]
    )
    source_status, source_body = _request(
        f"{base_url}/api/request-edit-replay/source?{source_query}",
        headers={
            "Authorization": "Bearer source-auth-secret",
            "X-Smoke-Case": "history-source",
        },
    )
    assert source_status == 200, f"Source route returned HTTP {source_status}"
    assert json.loads(source_body.decode("utf-8")) == {
        "source": True,
        "api_key": "source-response-api-key-secret",
    }, (
        f"Unexpected source response: {source_body!r}"
    )

    _check_management_page(base_url)
    source_record = _check_query_visibility(base_url)
    source_request_id = source_record.get("id")
    assert source_request_id is not None, f"Source history row has no id: {source_record!r}"
    source_snapshot = json.loads(json.dumps(source_record, ensure_ascii=False))
    source_response = source_record.get("response_details")
    assert isinstance(source_response, dict), (
        f"Source response is missing from request history: {source_record!r}"
    )
    assert source_response.get("status") == 200, (
        f"Source response status is incorrect: {source_response!r}"
    )
    assert source_response.get("body_type") == "json" and source_response.get("body_exists") is True, (
        f"Source response metadata is incorrect: {source_response!r}"
    )
    assert source_response.get("body") == {
        "source": True,
        "api_key": REDACTED_VALUE,
    }, f"Source response was not safely snapshotted: {source_response!r}"

    edits: dict[str, object] = {
        "method": "POST",
        "path": "/api/request-edit-replay/target",
        "query": {
            "origin": "edited-json",
            "tag": ["first", "second"],
            "token": "replay-query-secret",
        },
        "headers": {
            "Authorization": "Bearer replay-auth-secret",
            "Content-Type": "application/json",
            "X-Smoke-Case": "history-replay",
        },
        "body_type": "json",
        "body": {"event": "history-replay-smoke", "api_key": "replay-body-secret"},
    }
    result = _replay(base_url, source_request_id, edits)
    assert result.get("source_request_id") == source_request_id, (
        f"Replay response has the wrong source id: {result!r}"
    )
    replay_request_id = result.get("replay_request_id")
    assert replay_request_id is not None and replay_request_id != source_request_id, (
        f"Replay did not create a distinct request log row: {result!r}"
    )

    response = result.get("response")
    assert isinstance(response, dict), f"Replay response envelope is missing: {result!r}"
    assert response.get("status") == 201, f"Unexpected replay status: {response!r}"
    assert response.get("body_type") == "json", f"Unexpected response type: {response!r}"
    response_body = response.get("body")
    assert isinstance(response_body, dict) and response_body.get("accepted") is True, (
        f"Unexpected replay response body: {response_body!r}"
    )
    assert response_body.get("api_key") == REDACTED_VALUE, (
        f"Sensitive response data was not redacted: {response!r}"
    )

    requests = _request_log(base_url)
    assert len(requests) == 2, f"Expected source and replay history rows, got {requests!r}"
    unchanged_source = _find_request(requests, source_request_id)
    assert unchanged_source == source_snapshot, (
        "Replay changed the source history row: "
        f"before {source_snapshot!r}, after {unchanged_source!r}"
    )

    replay_request = _find_request(requests, replay_request_id)
    replay_response = replay_request.get("response_details")
    assert isinstance(replay_response, dict) and replay_response.get("status") == 201, (
        f"Replay response was not saved in request history: {replay_request!r}"
    )
    assert replay_response.get("body") == response_body, (
        f"Saved replay response differs from the replay result: {replay_response!r}"
    )
    expected_replay_fields = {
        "method": "POST",
        "path": "/api/request-edit-replay/target",
        "route": "/api/request-edit-replay/target",
        "query": {
            "origin": ["edited-json"],
            "tag": ["first", "second"],
            "token": REDACTED_VALUE,
        },
        "body": {"event": "history-replay-smoke", "api_key": REDACTED_VALUE},
        "status": 201,
    }
    for key, expected in expected_replay_fields.items():
        assert replay_request.get(key) == expected, (
            f"Replayed history {key} mismatch: expected {expected!r}, "
            f"got {replay_request.get(key)!r}"
        )
    headers = replay_request.get("headers")
    assert isinstance(headers, dict), f"Replay request headers are missing: {replay_request!r}"
    assert next(
        (value for name, value in headers.items() if name.lower() == "authorization"), None
    ) == REDACTED_VALUE, f"Replay authorization was not redacted: {replay_request!r}"

    serialized = json.dumps({"result": result, "requests": requests}, ensure_ascii=False)
    for secret in (
        "source-query-secret",
        "source-auth-secret",
        "replay-query-secret",
        "replay-auth-secret",
        "replay-body-secret",
        "response-api-key-secret",
        "source-response-api-key-secret",
    ):
        assert secret not in serialized, f"Sensitive value leaked through history replay: {secret}"


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(
        prefix="mockdock-request-history-replay-"
    ) as temporary_directory:
        scratch = Path(temporary_directory)
        spec_path = scratch / "request-history-replay-openapi.yaml"
        output_path = scratch / "server.log"
        _write_spec(spec_path)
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
                _check_history_replay(base_url)
            finally:
                _stop_server(process)
    print(
        "Request history replay smoke passed: management page, query visibility, "
        "and real HTTP replay."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, RuntimeError, ValueError) as error:
        print(f"Request history replay smoke failed: {error}", file=sys.stderr)
        raise SystemExit(1)
