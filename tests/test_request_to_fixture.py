"""HTTP regression test for turning a recorded request into a fixture."""

import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from mockdock.server import create_server


SPEC = """\
openapi: 3.0.3
info:
  title: 请求转 fixture 测试
  version: 1.0.0
paths:
  /catalog/search:
    get:
      parameters:
        - name: term
          in: query
          schema:
            type: string
        - name: access_token
          in: query
          schema:
            type: string
      responses:
        '200':
          description: 默认搜索结果
          content:
            application/json:
              example:
                items: []
    post:
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
      responses:
        '200':
          description: 默认搜索结果
          content:
            application/json:
              example:
                items: []
"""


def request_json(url, method="GET", payload=None, headers=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request_headers = dict(headers or {})
    if data is not None:
        request_headers["Content-Type"] = "application/json"
    request = Request(
        url,
        data=data,
        method=method,
        headers=request_headers,
    )
    try:
        response = urlopen(request, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        return response.status, response.headers, json.loads(raw) if raw else None


class RequestToFixtureSmokeTest(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.spec_path = Path(self.tempdir.name) / "openapi.yaml"
        self.spec_path.write_text(SPEC, encoding="utf-8")
        self.har_store_path = Path(self.tempdir.name) / "har-routes.json"
        self.sequence_store_path = Path(self.tempdir.name) / "sequences.json"
        self.server = None
        self._start_server()

    def _start_server(self):
        self.server = create_server(
            self.spec_path,
            port=0,
            har_store_path=self.har_store_path,
            sequence_store_path=self.sequence_store_path,
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self._stop_server()
        self.tempdir.cleanup()

    def _stop_server(self):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(timeout=2)
            self.server = None

    def _stop_and_restart_server(self):
        self._stop_server()
        self._start_server()

    def _create_fixture(self, request_id, name, response_body, conditions=None):
        payload = {
            "request_id": request_id,
            "name": name,
            "status": 202,
            "response_body": response_body,
            "content_type": "application/json",
        }
        if conditions is not None:
            payload["conditions"] = conditions
        return request_json(
            self.base_url + "/_mockdock/request-to-fixture",
            "POST",
            payload,
        )

    def test_recorded_request_creates_safe_rule_and_replays_fixture(self):
        secret = "request-to-fixture-secret-sentinel-71f4"
        query = urlencode({"term": "bluebird", "access_token": secret})
        status, _, original_body = request_json(
            f"{self.base_url}/catalog/search?{query}"
        )
        self.assertEqual((status, original_body), (200, {"items": []}))

        status, _, log_result = request_json(self.base_url + "/_mockdock/request-log")
        self.assertEqual(status, 200)
        recorded = log_result["requests"][0]
        self.assertEqual(recorded["route"], "/catalog/search")
        self.assertEqual(recorded["query"]["term"], ["bluebird"])
        self.assertEqual(recorded["query"]["access_token"], "[已脱敏]")
        self.assertNotIn(secret, json.dumps(recorded, ensure_ascii=False))

        fixture_name = "Recorded bluebird result"
        fixture_body = {"items": [{"id": "book-17", "title": "Bluebird"}]}
        status, _, _ = request_json(
            self.base_url + "/_mockdock/request-to-fixture",
            "POST",
            {
                "request_id": recorded["id"],
                "name": fixture_name,
                "status": 202,
                "response_body": fixture_body,
                "content_type": "application/json",
            },
        )
        self.assertEqual(status, 201)

        status, _, variants_result = request_json(
            self.base_url + "/_mockdock/response-variants"
        )
        self.assertEqual(status, 200)
        search_variants = next(
            route for route in variants_result["routes"] if route["id"] == "GET /catalog/search"
        )
        fixture_variant = next(
            item for item in search_variants["variants"] if item["name"] == fixture_name
        )
        self.assertEqual(fixture_variant["status"], 202)
        self.assertEqual(fixture_variant["body"], fixture_body)
        self.assertEqual(fixture_variant["body_type"], "json")

        status, _, rules_result = request_json(
            self.base_url + "/_mockdock/request-response-rules"
        )
        self.assertEqual(status, 200)
        search_rules = next(
            route for route in rules_result["routes"] if route["id"] == "GET /catalog/search"
        )
        rule = next(
            item
            for item in search_rules["rules"]
            if item["response_variant_id"] == fixture_variant["id"]
        )
        self.assertEqual(
            rule["conditions"],
            [{"source": "query", "key": "term", "op": "equals", "value": "bluebird"}],
        )
        self.assertNotIn(secret, json.dumps(rule, ensure_ascii=False))
        self.assertNotIn("[已脱敏]", json.dumps(rule, ensure_ascii=False))

        replay_status, response_headers, replay_body = request_json(
            f"{self.base_url}/catalog/search?{query}"
        )
        self.assertEqual((replay_status, replay_body), (202, fixture_body))
        self.assertEqual(response_headers.get("X-Mockdock-Match-Source"), "rule")
        self.assertEqual(
            response_headers.get("X-Mockdock-Matched-Rule-Id"), rule["id"]
        )

        unmatched_query = urlencode({"term": "robin", "access_token": secret})
        fallback_status, fallback_headers, fallback_body = request_json(
            f"{self.base_url}/catalog/search?{unmatched_query}"
        )
        self.assertEqual((fallback_status, fallback_body), (200, {"items": []}))
        self.assertEqual(fallback_headers.get("X-Mockdock-Match-Source"), "default")
        self.assertIsNone(fallback_headers.get("X-Mockdock-Matched-Rule-Id"))

        self._stop_and_restart_server()
        replay_status, replay_headers, replay_body = request_json(
            f"{self.base_url}/catalog/search?{query}"
        )
        self.assertEqual((replay_status, replay_body), (202, fixture_body))
        self.assertEqual(replay_headers.get("X-Mockdock-Match-Source"), "rule")
        self.assertEqual(
            replay_headers.get("X-Mockdock-Matched-Rule-Id"), rule["id"]
        )

    def test_post_request_candidates_are_safe_and_edited_conditions_match(self):
        query = urlencode({"term": "nesting", "access_token": "query-secret-39f1"})
        headers = {
            "X-Workspace": "birds",
            "Authorization": "Bearer header-secret-39f1",
        }
        request_body = {
            "filter": {"color": "teal"},
            "credentials": {"api_token": "body-secret-39f1"},
        }
        request_url = f"{self.base_url}/catalog/search?{query}"
        status, _, original_body = request_json(
            request_url, "POST", request_body, headers
        )
        self.assertEqual((status, original_body), (200, {"items": []}))

        status, _, log_result = request_json(self.base_url + "/_mockdock/request-log")
        self.assertEqual(status, 200)
        recorded = log_result["requests"][0]
        self.assertTrue(recorded["fixture_supported"])
        self.assertNotIn("query-secret-39f1", json.dumps(recorded, ensure_ascii=False))
        self.assertNotIn("header-secret-39f1", json.dumps(recorded, ensure_ascii=False))
        self.assertNotIn("body-secret-39f1", json.dumps(recorded, ensure_ascii=False))
        candidates = recorded["fixture_conditions"]
        self.assertIn(
            {"source": "query", "key": "term", "op": "equals", "value": "nesting"},
            candidates,
        )
        self.assertIn(
            {
                "source": "header",
                "key": "X-Workspace",
                "op": "equals",
                "value": "birds",
            },
            candidates,
        )
        self.assertIn(
            {
                "source": "json",
                "key": "filter.color",
                "op": "equals",
                "value": "teal",
            },
            candidates,
        )
        self.assertNotIn("api_token", json.dumps(candidates, ensure_ascii=False))

        edited_conditions = [
            {
                "source": "query",
                "key": "term",
                "op": "equals",
                "value": "nesting",
            },
            {"source": "header", "key": "X-Workspace", "op": "exists"},
            {
                "source": "json",
                "key": "filter.color",
                "op": "equals",
                "value": "teal",
            },
            {"source": "json", "key": "filter.archived", "op": "missing"},
        ]
        fixture_body = {"items": [{"id": "nest-8", "color": "teal"}]}
        status, _, created = self._create_fixture(
            recorded["id"], "Nested search fixture", fixture_body, edited_conditions
        )
        self.assertEqual(status, 201)
        self.assertEqual(created["rule"]["conditions"], edited_conditions)

        replay_status, replay_headers, replay_body = request_json(
            request_url, "POST", request_body, headers
        )
        self.assertEqual((replay_status, replay_body), (202, fixture_body))
        self.assertEqual(replay_headers.get("X-Mockdock-Match-Source"), "rule")
        self.assertEqual(
            replay_headers.get("X-Mockdock-Matched-Rule-Id"), created["rule"]["id"]
        )

        changed_body = {"filter": {"color": "teal", "archived": True}}
        fallback_status, fallback_headers, fallback_body = request_json(
            request_url, "POST", changed_body, headers
        )
        self.assertEqual((fallback_status, fallback_body), (200, {"items": []}))
        self.assertEqual(fallback_headers.get("X-Mockdock-Match-Source"), "default")

        self._stop_and_restart_server()
        replay_status, _, replay_body = request_json(
            request_url, "POST", request_body, headers
        )
        self.assertEqual((replay_status, replay_body), (202, fixture_body))

    def test_fixture_precedes_an_existing_catch_all_rule(self):
        rules_url = self.base_url + "/_mockdock/request-response-rules"
        variants_url = self.base_url + "/_mockdock/response-variants"
        status, _, rules_result = request_json(rules_url)
        self.assertEqual(status, 200)
        route = next(
            item for item in rules_result["routes"] if item["id"] == "GET /catalog/search"
        )
        status, _, variant_result = request_json(
            variants_url,
            "POST",
            {
                "route_id": "GET /catalog/search",
                "variant": {
                    "id": "existing-catch-all",
                    "name": "Existing catch-all",
                    "status": 209,
                    "body": {"source": "catch-all"},
                },
            },
        )
        self.assertEqual(status, 201)
        status, _, _ = request_json(
            rules_url,
            "PUT",
            {
                "route_id": "GET /catalog/search",
                "default_response_id": route["selected"],
                "rules": [
                    {
                        "id": "existing-catch-all-rule",
                        "name": "Existing catch-all rule",
                        "response_variant_id": variant_result["variant"]["id"],
                        "conditions": [],
                    }
                ],
            },
        )
        self.assertEqual(status, 200)

        request_url = self.base_url + "/catalog/search?term=priority"
        status, _, _ = request_json(request_url)
        self.assertEqual(status, 209)
        status, _, log_result = request_json(self.base_url + "/_mockdock/request-log")
        self.assertEqual(status, 200)
        recorded = log_result["requests"][0]
        fixture_body = {"source": "request-fixture"}
        status, _, created = self._create_fixture(
            recorded["id"],
            "Priority fixture",
            fixture_body,
            [
                {
                    "source": "query",
                    "key": "term",
                    "op": "equals",
                    "value": "priority",
                }
            ],
        )
        self.assertEqual(status, 201)

        status, headers, body = request_json(request_url)
        self.assertEqual((status, body), (202, fixture_body))
        self.assertEqual(headers.get("X-Mockdock-Matched-Rule-Id"), created["rule"]["id"])

        catch_all_status, _, catch_all_body = request_json(
            self.base_url + "/catalog/search?term=another"
        )
        self.assertEqual((catch_all_status, catch_all_body), (209, {"source": "catch-all"}))

    def test_empty_conditions_create_an_unconditional_fixture(self):
        request_url = self.base_url + "/catalog/search?access_token=only-sensitive-value"
        status, _, _ = request_json(request_url)
        self.assertEqual(status, 200)
        status, _, log_result = request_json(self.base_url + "/_mockdock/request-log")
        self.assertEqual(status, 200)
        recorded = log_result["requests"][0]
        self.assertEqual(recorded["fixture_conditions"], [])
        self.assertFalse(recorded["fixture_supported"])

        fixture_body = {"items": [{"id": "always", "title": "Unconditional"}]}
        status, _, created = self._create_fixture(
            recorded["id"], "Unconditional fixture", fixture_body, []
        )
        self.assertEqual(status, 201)
        self.assertEqual(created["rule"]["conditions"], [])

        status, headers, body = request_json(self.base_url + "/catalog/search?term=anything")
        self.assertEqual((status, body), (202, fixture_body))
        self.assertEqual(headers.get("X-Mockdock-Matched-Rule-Id"), created["rule"]["id"])

        other_method_status, other_method_headers, other_method_body = request_json(
            self.base_url + "/catalog/search", "POST", {"filter": {}}
        )
        self.assertEqual((other_method_status, other_method_body), (200, {"items": []}))
        self.assertEqual(
            other_method_headers.get("X-Mockdock-Match-Source"), "default"
        )

    def test_request_to_fixture_rejects_unsupported_methods_and_har_records(self):
        status, _, body = request_json(
            self.base_url + "/_mockdock/request-to-fixture", "GET"
        )
        self.assertEqual(status, 405)
        self.assertIsInstance(body, dict)

        har = {
            "log": {
                "version": "1.2",
                "entries": [
                    {
                        "request": {
                            "method": "GET",
                            "url": "https://example.test/har-only?record=source",
                            "headers": [],
                        },
                        "response": {
                            "status": 206,
                            "headers": [
                                {
                                    "name": "Content-Type",
                                    "value": "application/json",
                                }
                            ],
                            "content": {
                                "mimeType": "application/json",
                                "text": '{"source":"har"}',
                            },
                        },
                    }
                ]
            }
        }
        status, _, imported = request_json(
            self.base_url + "/_mockdock/har/import",
            "POST",
            {"har": har, "selected": [0]},
        )
        self.assertEqual(status, 200)
        self.assertEqual(imported["routes"][0]["path"], "/har-only")

        status, _, _ = request_json(self.base_url + "/har-only?record=source")
        self.assertEqual(status, 206)
        status, _, log_result = request_json(self.base_url + "/_mockdock/request-log")
        self.assertEqual(status, 200)
        har_request = log_result["requests"][0]
        self.assertEqual(har_request["path"], "/har-only")
        status, _, error_result = self._create_fixture(
            har_request["id"], "Unsupported HAR fixture", {"source": "fixture"}
        )
        self.assertEqual(status, 400)
        self.assertIn("error", error_result)

    def test_request_to_fixture_rejects_method_mismatched_openapi_record(self):
        status, _, _ = request_json(
            self.base_url + "/catalog/search?term=unsupported-method", "DELETE"
        )
        self.assertEqual(status, 405)

        status, _, log_result = request_json(self.base_url + "/_mockdock/request-log")
        self.assertEqual(status, 200)
        recorded = log_result["requests"][0]
        self.assertEqual(recorded["method"], "DELETE")

        status, _, error_result = self._create_fixture(
            recorded["id"], "Method-mismatched fixture", {"source": "fixture"}
        )
        self.assertIn(status, {400, 404})
        self.assertIn("error", error_result)


if __name__ == "__main__":
    unittest.main()
