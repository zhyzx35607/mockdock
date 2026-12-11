"""Smoke test response-variant management through the running HTTP server."""

import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from mockdock.response_variants import ResponseVariantStore, route_id
from mockdock.server import create_server
from mockdock.stateful_scenarios import StatefulScenarioStore


ROOT = Path(__file__).resolve().parents[1]
SPEC = """\
openapi: 3.0.3
info:
  title: 响应变体测试
  version: 1.0.0
paths:
  /items:
    get:
      responses:
        '200':
          description: 默认列表
          content:
            application/json:
              example:
                items: [1]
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
        response = urlopen(request, timeout=15)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        return response.status, response.headers, json.loads(raw) if raw else None


class ResponseVariantsSmokeTest(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory(dir=ROOT)
        self.spec_path = Path(self.tempdir.name) / "openapi.yaml"
        self.spec_path.write_text(SPEC, encoding="utf-8")
        self._start_server()

    def tearDown(self):
        self._stop_server()
        self.tempdir.cleanup()

    def _start_server(self):
        self.server = create_server(self.spec_path, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def _stop_server(self):
        if getattr(self, "server", None) is not None:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(timeout=2)
            self.server = None

    def _manage(self, method, payload=None, selected=False):
        endpoint = "/_mockdock/response-variants"
        if selected:
            endpoint += "/selected"
        return request_json(self.base_url + endpoint, method, payload)

    def _assert_response(self, status, body, headers=None):
        actual_status, actual_headers, actual_body = request_json(
            f"{self.base_url}/items"
        )
        self.assertEqual(actual_status, status)
        self.assertEqual(actual_body, body)
        for name, value in (headers or {}).items():
            self.assertEqual(actual_headers.get(name), value)

    def test_manage_select_and_persist_responses(self):
        with urlopen(self.base_url + "/") as response:
            page = response.read().decode("utf-8")
        self.assertIn("panel.id = 'response-variants';", page)
        self.assertIn("selection.id = 'response-variant-select';", page)

        route_id = "GET /items"
        self._assert_response(200, {"items": [1]})

        empty = {
            "id": "empty-result",
            "name": "空结果",
            "status": 204,
            "headers": {"X-Result-State": "empty"},
            "body": None,
        }
        status, _, _ = self._manage(
            "POST", {"route_id": route_id, "variant": empty}
        )
        self.assertEqual(status, 201)
        status, _, _ = self._manage(
            "PUT",
            {"route_id": route_id, "variant_id": empty["id"]},
            selected=True,
        )
        self.assertEqual(status, 200)
        self._assert_response(204, None, {"X-Result-State": "empty"})

        error = {
            "id": "business-error",
            "name": "业务错误",
            "status": 422,
            "headers": {"X-Error-Code": "ITEMS_UNAVAILABLE"},
            "body": {"code": "ITEMS_UNAVAILABLE", "message": "暂时不可用"},
        }
        status, _, _ = self._manage("POST", {"route_id": route_id, "variant": error})
        self.assertEqual(status, 201)
        status, _, _ = self._manage(
            "PUT",
            {"route_id": route_id, "variant_id": error["id"]},
            selected=True,
        )
        self.assertEqual(status, 200)
        self._assert_response(422, error["body"], {"X-Error-Code": "ITEMS_UNAVAILABLE"})

        edited = {
            **error,
            "status": 429,
            "headers": {"X-Error-Code": "ITEMS_RATE_LIMITED"},
            "body": {"code": "ITEMS_RATE_LIMITED", "retry": True},
        }
        status, _, _ = self._manage(
            "PATCH",
            {"route_id": route_id, "variant_id": error["id"], "variant": edited},
        )
        self.assertEqual(status, 200)
        self._assert_response(429, edited["body"], {"X-Error-Code": "ITEMS_RATE_LIMITED"})

        disposable = {**empty, "id": "temporary", "name": "临时响应"}
        status, _, _ = self._manage("POST", {"route_id": route_id, "variant": disposable})
        self.assertEqual(status, 201)
        status, _, _ = self._manage(
            "DELETE", {"route_id": route_id, "variant_id": disposable["id"]}
        )
        self.assertEqual(status, 200)

        status, _, listing = self._manage("GET")
        self.assertEqual(status, 200)
        route = next(route for route in listing["routes"] if route["id"] == route_id)
        self.assertEqual(route["selected"], error["id"])
        self.assertNotIn("temporary", {item["id"] for item in route["variants"]})

        self._stop_server()
        self._start_server()
        status, _, listing = self._manage("GET")
        route = next(route for route in listing["routes"] if route["id"] == route_id)
        self.assertEqual(status, 200)
        self.assertEqual(route["selected"], error["id"])
        self._assert_response(429, edited["body"], {"X-Error-Code": "ITEMS_RATE_LIMITED"})

    def test_existing_scenario_ids_survive_persistence(self):
        long_id = "legacy-" + "x" * 100
        spaced_id = " legacy "
        route = {
            "method": "GET",
            "path": "/items",
            "status": 200,
            "response_example": {"items": []},
            "operation": {
                "x-mockdock-scenarios": {
                    "default": spaced_id,
                    "scenarios": {
                        long_id: {"status": 201, "body": {"source": "long"}},
                        spaced_id: {"status": 202, "body": {"source": "spaced"}},
                    },
                }
            },
        }
        route_identifier = "GET /items"

        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "variants.json"
            store = ResponseVariantStore([route], path)
            store.update(route_identifier, long_id, {"name": "更新后的旧场景"})
            store.select(route_identifier, spaced_id)

            restored = ResponseVariantStore([route], path)
            response = restored.response(route_identifier)

        self.assertEqual(response["id"], spaced_id)
        self.assertEqual(response["body"], {"source": "spaced"})
        self.assertEqual(len(long_id), 107)

    def test_har_query_identity_and_text_response_defaults(self):
        route = {
            "method": "GET",
            "path": "/items",
            "har_imported": True,
            "query_params": {"term": ["café"], "tag": ["red", "green"]},
            "status": 206,
            "response_example": "partial response",
            "response_headers": {"Content-Type": "text/plain; charset=utf-8"},
            "body_type": "text",
            "operation": {},
        }
        identifier = "GET /items?tag=red&tag=green&term=caf%C3%A9"
        variants = ResponseVariantStore([route])
        state = StatefulScenarioStore([route])

        self.assertEqual(route_id(route), identifier)
        self.assertEqual(variants.response(identifier)["status"], 206)
        self.assertEqual(variants.response(identifier)["body"], "partial response")
        self.assertEqual(variants.response(identifier)["body_type"], "text")
        self.assertEqual(
            variants.response(identifier)["headers"]["Content-Type"],
            "text/plain; charset=utf-8",
        )
        self.assertEqual(state.list_routes()[0]["id"], identifier)
        self.assertEqual(
            route_id({**route, "query_params": {}}), "GET /items?"
        )


if __name__ == "__main__":
    unittest.main()
