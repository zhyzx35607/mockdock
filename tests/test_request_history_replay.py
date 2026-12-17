"""Validation and redaction tests for request-history replay helpers."""

import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from mockdock.server import create_server
from mockdock.request_history_replay import (
    RequestReplayError,
    prepare_request_replay,
    redact_replay_body,
)
from mockdock.redaction import REDACTED_VALUE


class RequestHistoryReplayTest(unittest.TestCase):
    def setUp(self):
        self.source = {
            "method": "POST",
            "path": "/api/items",
            "query": {},
            "headers": {"Content-Type": "text/plain"},
            "body": "original body",
        }

    def test_rejects_dot_segments_and_ambiguous_encoded_paths(self):
        invalid_paths = (
            "/api/./items",
            "/api/../_mockdock/request-log",
            "/%2e%2e/_mockdock/request-log",
            "/api/.%2E/items",
            "/api%2f..%2fitems",
            "/api/%5c..%5citems",
            "/api/%0d%0aX-Test:value",
            "/api/%7fitems",
            "/api/%zz/items",
            "/api/%",
        )
        for path in invalid_paths:
            with self.subTest(path=path):
                with self.assertRaises(RequestReplayError):
                    prepare_request_replay(self.source, {"path": path})

    def test_rejects_double_encoded_path_controls_and_admin_route(self):
        for path in ("/api/%250ditems", "/api/%255citems", "/%255fmockdock/request-log"):
            with self.subTest(path=path):
                with self.assertRaises(RequestReplayError):
                    prepare_request_replay(self.source, {"path": path})

    def test_edited_json_null_is_encoded_as_json_null(self):
        request = prepare_request_replay(self.source, {"body": None})

        self.assertEqual(request["body"], None)
        self.assertEqual(request["body_type"], "json")
        self.assertEqual(request["body_bytes"], b"null")

    def test_explicit_none_body_type_sends_no_body(self):
        request = prepare_request_replay(
            self.source,
            {"body": None, "body_type": "none"},
        )

        self.assertEqual(request["body_type"], "none")
        self.assertEqual(request["body_bytes"], b"")

    def test_unedited_source_without_body_remains_bodyless(self):
        source = {**self.source, "body": None}

        request = prepare_request_replay(source, {})

        self.assertEqual(request["body_type"], "none")
        self.assertEqual(request["body_bytes"], b"")

    def test_redacts_sensitive_fields_in_text_json(self):
        body = '{"token":"text-secret","profile":{"password":"nested-secret"},"name":"Ada"}'

        redacted = redact_replay_body(body, "text")

        self.assertNotIn("text-secret", redacted)
        self.assertNotIn("nested-secret", redacted)
        self.assertIn(REDACTED_VALUE, redacted)
        self.assertIn('"name":"Ada"', redacted)

    def test_redacts_json_style_sensitive_fields_embedded_in_text(self):
        body = 'event payload={"apiKey":"inline-secret","name":"Ada"} received'

        redacted = redact_replay_body(body, "text")

        self.assertNotIn("inline-secret", redacted)
        self.assertIn(REDACTED_VALUE, redacted)
        self.assertIn('"name":"Ada"', redacted)

    def test_redacts_nested_sensitive_json_embedded_in_text(self):
        body = 'event payload={"token":{"value":"nested-inline-secret"}} received'

        redacted = redact_replay_body(body, "text")

        self.assertNotIn("nested-inline-secret", redacted)
        self.assertIn(REDACTED_VALUE, redacted)


class RequestHistoryReplayHTTPTest(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        spec_path = Path(self.tempdir.name) / "openapi.yaml"
        spec_path.write_text(
            """\
openapi: 3.0.3
info:
  title: Request replay test
  version: 1.0.0
paths:
  /api/items:
    post:
      responses:
        '200':
          description: Item received
          content:
            application/json:
              example: {received: true}
""",
            encoding="utf-8",
        )
        self.server = create_server(spec_path, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.tempdir.cleanup()

    def request_json(self, url, method="GET", payload=None, headers=None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request_headers = dict(headers or {})
        if data is not None:
            request_headers.setdefault("Content-Type", "application/json")
        request = Request(url, data=data, method=method, headers=request_headers)
        with urlopen(request, timeout=5) as response:
            return response.status, json.load(response)

    def test_empty_edits_replay_recorded_request_without_changing_routes(self):
        original_body = {"item": {"sku": "sku-204", "quantity": 3}}
        status, _ = self.request_json(
            self.base_url + "/api/items?category=hardware&tag=first&tag=second",
            method="POST",
            payload=original_body,
            headers={"X-Replay-Probe": "source-header"},
        )
        self.assertEqual(status, 200)

        _, routes_before = self.request_json(self.base_url + "/_mockdock/routes")
        _, history = self.request_json(self.base_url + "/_mockdock/request-log")
        source = next(entry for entry in history["requests"] if entry["path"] == "/api/items")

        status, replay_result = self.request_json(
            self.base_url + f"/_mockdock/request-log/{source['id']}/replay",
            method="POST",
            payload={},
        )
        self.assertEqual(status, 200)
        self.assertEqual(replay_result["source_request_id"], source["id"])

        _, updated_history = self.request_json(self.base_url + "/_mockdock/request-log")
        replay = next(
            entry
            for entry in updated_history["requests"]
            if entry["id"] == replay_result["replay_request_id"]
        )
        self.assertEqual(replay["method"], source["method"])
        self.assertEqual(replay["path"], source["path"])
        self.assertEqual(replay["query"], source["query"])
        self.assertEqual(replay["body_type"], source["body_type"])
        self.assertEqual(replay["body"], original_body)
        self.assertEqual(replay["body"], source["body"])
        source_headers = {name.lower(): value for name, value in source["headers"].items()}
        replay_headers = {name.lower(): value for name, value in replay["headers"].items()}
        for header in ("content-type", "x-replay-probe"):
            self.assertEqual(replay_headers[header], source_headers[header])

        _, routes_after = self.request_json(self.base_url + "/_mockdock/routes")
        self.assertEqual(routes_after, routes_before)

    def test_request_history_displays_actual_response_duration_and_missing_duration(self):
        try:
            from playwright.sync_api import expect, sync_playwright
        except ImportError:
            self.skipTest("Browser regression requires Python Playwright and Chromium")

        request = Request(self.base_url + "/api/items", data=b"{}", method="POST")
        with urlopen(request, timeout=5) as response:
            actual_duration = response.headers["X-Mockdock-Response-Time-Ms"]
            response.read()
        self.assertGreaterEqual(int(actual_duration), 0)

        with self.assertRaises(HTTPError) as error:
            self.request_json(self.base_url + "/api/items")
        with error.exception as response:
            self.assertEqual(response.status, 405)
            response.read()

        _, history = self.request_json(self.base_url + "/_mockdock/request-log")
        records = {record["method"]: record for record in history["requests"]}
        expected_durations = {
            records["POST"]["id"]: f"响应耗时：{actual_duration} ms",
            records["GET"]["id"]: "响应耗时：未记录",
        }

        with sync_playwright() as playwright:
            if not Path(playwright.chromium.executable_path).is_file():
                self.skipTest("Browser regression requires Playwright Chromium")
            browser = playwright.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page.goto(self.base_url, wait_until="domcontentloaded")
                for tab, record_list in (
                    ("#request-log-tab", "#request-log-list"),
                    ("#routes-tab", "#route-request-history-list"),
                ):
                    page.locator(tab).click()
                    if tab == "#routes-tab":
                        page.locator("#routes .route").click()
                    expect(page.locator(record_list + " .request-record")).to_have_count(2)
                    for request_id, duration in expected_durations.items():
                        with self.subTest(history=record_list, request_id=request_id):
                            record = page.locator(
                                f'{record_list} .request-record[data-request-id="{request_id}"]'
                            )
                            expect(record.locator(".request-record-response-duration")).to_have_text(
                                duration
                            )
                            if record.get_attribute("open") is None:
                                record.locator("summary").click()
                            response_detail = record.locator(
                                ".request-record-content > .request-log-response-detail"
                            ).first
                            expect(
                                response_detail.locator(".request-log-response-duration")
                            ).to_have_text(duration)
            finally:
                browser.close()


if __name__ == "__main__":
    unittest.main()
