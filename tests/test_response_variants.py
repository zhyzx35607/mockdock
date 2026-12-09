"""End-to-end coverage for editing and selecting persisted route responses."""

import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from mockdock.server import create_server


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
        response = urlopen(request, timeout=2)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        body = json.loads(raw) if raw else None
        return response.status, response.headers, body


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

    def _route(self):
        status, _, listing = request_json(
            f"{self.base_url}/_mockdock/response-variants"
        )
        self.assertEqual(status, 200)
        return next(route for route in listing["routes"] if route["id"] == "GET /items")

    def _manage(self, method, payload=None, selected=False):
        endpoint = "/_mockdock/response-variants"
        if selected:
            endpoint += "/selected"
        return request_json(self.base_url + endpoint, method, payload)

    def _assert_response(self, status, body, headers=None, absent_headers=()):
        actual_status, actual_headers, actual_body = request_json(
            f"{self.base_url}/items"
        )
        self.assertEqual(actual_status, status)
        self.assertEqual(actual_body, body)
        for name, value in (headers or {}).items():
            self.assertEqual(actual_headers.get(name), value)
        for name in absent_headers:
            self.assertIsNone(actual_headers.get(name))

    def test_crud_validation_and_http_responses(self):
        route_id = "GET /items"
        self._assert_response(200, {"items": [1]})

        empty_variant = {
            "id": "empty-result",
            "name": "空结果",
            "status": 204,
            "headers": {"X-Result-State": "empty"},
            "body": {"ignored": True},
        }
        status, _, _ = self._manage(
            "POST", {"route_id": route_id, "variant": empty_variant}
        )
        self.assertEqual(status, 201)
        status, _, invalid = self._manage(
            "POST",
            {
                "route_id": route_id,
                "variant": {**empty_variant, "id": "interim", "status": 199},
            },
        )
        self.assertEqual(status, 400)
        self.assertIn("200 到 599", invalid["error"])
        status, _, invalid = self._manage(
            "POST",
            {
                "route_id": route_id,
                "variant": {
                    **empty_variant,
                    "id": "invalid-header",
                    "headers": {"X-Message": "响应头"},
                },
            },
        )
        self.assertEqual(status, 400)
        self.assertIn("HTTP 不支持", invalid["error"])
        status, _, _ = self._manage(
            "PUT",
            {"route_id": route_id, "variant_id": empty_variant["id"]},
            selected=True,
        )
        self.assertEqual(status, 200)
        self._assert_response(
            204,
            None,
            {"X-Result-State": "empty"},
            absent_headers=("Content-Length",),
        )

        error_variant = {
            "id": "business-error",
            "name": "业务错误",
            "description": "服务暂时不可用",
            "status": 422,
            "headers": {"X-Error-Code": "ITEMS_UNAVAILABLE"},
            "body": {"code": "ITEMS_UNAVAILABLE", "message": "暂时不可用"},
        }
        status, _, _ = self._manage(
            "POST", {"route_id": route_id, "variant": error_variant}
        )
        self.assertEqual(status, 201)

        status, _, _ = self._manage(
            "PUT",
            {"route_id": route_id, "variant_id": error_variant["id"]},
            selected=True,
        )
        self.assertEqual(status, 200)
        self._assert_response(
            422, error_variant["body"], {"X-Error-Code": "ITEMS_UNAVAILABLE"}
        )

        edited = {
            **error_variant,
            "description": "限流后暂时不可用",
            "status": 429,
            "headers": {"X-Error-Code": "ITEMS_RATE_LIMITED"},
            "body": {"code": "ITEMS_RATE_LIMITED", "retry": True},
        }
        status, _, _ = self._manage(
            "PATCH",
            {
                "route_id": route_id,
                "variant_id": error_variant["id"],
                "variant": edited,
            },
        )
        self.assertEqual(status, 200)
        self._assert_response(
            429, edited["body"], {"X-Error-Code": "ITEMS_RATE_LIMITED"}
        )

        disposable = {**error_variant, "id": "to-delete", "name": "临时响应"}
        status, _, _ = self._manage(
            "POST", {"route_id": route_id, "variant": disposable}
        )
        self.assertEqual(status, 201)
        status, _, _ = self._manage(
            "DELETE",
            {"route_id": route_id, "variant_id": disposable["id"]},
        )
        self.assertEqual(status, 200)
        self.assertNotIn(
            "to-delete", {item["id"] for item in self._route()["variants"]}
        )

    def test_selected_response_persists_after_restart(self):
        route_id = "GET /items"
        variant = {
            "id": "business-error",
            "name": "业务错误",
            "status": 422,
            "headers": {"X-Error-Code": "ITEMS_UNAVAILABLE"},
            "body": {"code": "ITEMS_UNAVAILABLE", "message": "暂时不可用"},
        }
        status, _, _ = self._manage(
            "POST", {"route_id": route_id, "variant": variant}
        )
        self.assertEqual(status, 201)
        status, _, _ = self._manage(
            "PUT",
            {"route_id": route_id, "variant_id": variant["id"]},
            selected=True,
        )
        self.assertEqual(status, 200)
        edited = {
            **variant,
            "status": 429,
            "headers": {"X-Error-Code": "ITEMS_RATE_LIMITED"},
            "body": {"code": "ITEMS_RATE_LIMITED", "retry": True},
        }
        status, _, _ = self._manage(
            "PATCH",
            {
                "route_id": route_id,
                "variant_id": variant["id"],
                "variant": edited,
            },
        )
        self.assertEqual(status, 200)

        route = self._route()
        self.assertEqual(route["selected"], variant["id"])
        self._stop_server()
        self._start_server()
        route = self._route()
        self.assertEqual(route["selected"], variant["id"])
        self.assertIn(variant["id"], {item["id"] for item in route["variants"]})
        self._assert_response(
            429, edited["body"], {"X-Error-Code": "ITEMS_RATE_LIMITED"}
        )


if __name__ == "__main__":
    unittest.main()
