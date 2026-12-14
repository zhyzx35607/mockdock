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
"""


def request_json(url, method="GET", payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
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
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.tempdir.cleanup()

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
        self.assertIn(status, {200, 201})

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


if __name__ == "__main__":
    unittest.main()
