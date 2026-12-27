"""Exercise global scenario management against real HTTP product endpoints."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from mockdock.server import create_server


SCENARIOS = {
    "success": {
        "/products": {"status": 200, "body": {"items": [{"id": "p-001", "name": "键盘"}]}},
        "/products/{product_id}": {"status": 200, "body": {"id": "p-001", "name": "键盘"}},
    },
    "empty": {
        "/products": {"status": 200, "body": {"items": []}},
        "/products/{product_id}": {"status": 404, "body": {"code": "PRODUCT_NOT_FOUND"}},
    },
    "business-error": {
        "/products": {
            "status": 503,
            "headers": {"X-Error-Code": "CATALOG_UNAVAILABLE"},
            "body": {"code": "CATALOG_UNAVAILABLE", "message": "商品服务暂时不可用"},
        },
        "/products/{product_id}": {
            "status": 503,
            "headers": {"X-Error-Code": "PRODUCT_UNAVAILABLE"},
            "body": {"code": "PRODUCT_UNAVAILABLE", "message": "商品详情暂时不可用"},
        },
    },
}
HEALTH_BODY = {"status": "ok", "service": "catalog"}
ROUTES = {"/products": "/products", "/products/{product_id}": "/products/p-001"}


def make_spec() -> dict:
    paths = {}
    for path in ROUTES:
        paths[path] = {
            "get": {
                "responses": {
                    "200": {
                        "description": "商品响应",
                        "content": {
                            "application/json": {"example": SCENARIOS["success"][path]["body"]}
                        },
                    }
                },
                "x-mockdock-scenarios": {
                    "default": "success",
                    "scenarios": {
                        name: definitions[path] for name, definitions in SCENARIOS.items()
                    },
                },
            }
        }
    paths["/health"] = {
        "get": {
            "responses": {
                "200": {
                    "description": "不参与场景切换",
                    "content": {"application/json": {"example": HEALTH_BODY}},
                }
            }
        }
    }
    return {
        "openapi": "3.0.3",
        "info": {"title": "全局场景切换测试", "version": "1.0.0"},
        "paths": paths,
    }


def request_json(url: str, method: str = "GET", payload=None, headers=None, raw_body=None):
    data = (
        raw_body
        if raw_body is not None
        else None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    )
    request_headers = dict(headers or {})
    if data is not None:
        request_headers["Content-Type"] = "application/json"
    request = Request(url, data=data, method=method, headers=request_headers)
    try:
        response = urlopen(request, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        return (
            response.status,
            {name.lower(): value for name, value in response.headers.items()},
            json.loads(raw) if raw else None,
        )


class ScenarioSwitchTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="mockdock-scenario-switch-test-")
        self.addCleanup(temporary.cleanup)
        spec_path = Path(temporary.name) / "openapi.json"
        spec_path.write_text(json.dumps(make_spec(), ensure_ascii=False), encoding="utf-8")
        self.server = create_server(spec_path, host="127.0.0.1", port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.addCleanup(self._stop_server)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def _stop_server(self):
        if self.thread.is_alive():
            self.server.shutdown()
            self.thread.join(timeout=3)
        self.server.server_close()

    def _manage(self, method="GET", payload=None, raw_body=None):
        return request_json(
            f"{self.base_url}/_mockdock/scenario",
            method,
            payload,
            raw_body=raw_body,
        )

    def _assert_state(self, expected, state=None):
        if state is None:
            status, _, state = self._manage()
            self.assertEqual(status, 200, state)
        self.assertIn("scenario", state)
        self.assertEqual(state["scenario"], expected)
        self.assertIsInstance(state["scenarios"], list)
        inventory = {entry["id"]: entry for entry in state["scenarios"]}
        self.assertEqual(len(inventory), len(state["scenarios"]))
        expected_routes = {f"GET {path}" for path in ROUTES}
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario):
                self.assertIn(scenario, inventory)
                self.assertIsInstance(inventory[scenario]["name"], str)
                self.assertTrue(inventory[scenario]["name"])
                self.assertEqual(set(inventory[scenario]["routes"]), expected_routes)
        return state

    def _select(self, scenario):
        status, _, state = self._manage("PUT", {"scenario": scenario})
        self.assertEqual(status, 200, state)
        self._assert_state(scenario, state)
        self._assert_state(scenario)

    def _assert_product(self, path, scenario, suffix="", headers=None):
        status, actual_headers, body = request_json(
            self.base_url + ROUTES[path] + suffix, headers=headers
        )
        expected = SCENARIOS[scenario][path]
        self.assertEqual(status, expected["status"])
        self.assertEqual(body, expected["body"])
        self.assertEqual(actual_headers.get("x-mockdock-scenario-id"), scenario)
        for name, value in expected.get("headers", {}).items():
            self.assertEqual(actual_headers.get(name.lower()), value)

    def _assert_health(self):
        status, _, body = request_json(f"{self.base_url}/health")
        self.assertEqual(status, 200)
        self.assertEqual(body, HEALTH_BODY)

    def test_lists_scenarios_and_starts_with_route_defaults(self):
        self._assert_state(None)
        for path in ROUTES:
            self._assert_product(path, "success")
        self._assert_health()

    def test_switching_all_three_scenarios_updates_both_products_only(self):
        self._assert_health()
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario):
                self._select(scenario)
                for path in ROUTES:
                    self._assert_product(path, scenario)
                self._assert_health()

    def test_clearing_global_selection_restores_both_route_defaults(self):
        self._select("business-error")
        for path in ROUTES:
            self._assert_product(path, "business-error")
        self._select(None)
        for path in ROUTES:
            self._assert_product(path, "success")
        self._assert_health()

    def test_request_overrides_do_not_mutate_global_selection(self):
        self._select("business-error")
        for path in ROUTES:
            with self.subTest(path=path):
                self._assert_product(path, "success", headers={"X-Mockdock-Scenario": "success"})
                self._assert_product(path, "empty", suffix="?__scenario=empty")
                self._assert_product(
                    path,
                    "success",
                    suffix="?__scenario=empty",
                    headers={"X-Mockdock-Scenario": "success"},
                )
                self._assert_product(path, "business-error")
                self._assert_state("business-error")
        self._assert_health()

    def test_unknown_request_override_falls_back_without_changing_global_selection(self):
        self._select("empty")
        for path in ROUTES:
            self._assert_product(path, "empty", headers={"X-Mockdock-Scenario": "unknown"})
            self._assert_product(path, "empty", suffix="?__scenario=unknown")
        self._assert_state("empty")
        self._assert_health()

    def test_invalid_management_payload_preserves_current_selection(self):
        self._select("empty")
        invalid_payloads = (
            {},
            [],
            {"scenario": 12},
            {"scenario": True},
            {"scenario": "unknown-scenario"},
            {"scenario": "   "},
        )
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                status, _, body = self._manage("PUT", payload)
                self.assertEqual(status, 400, body)
                self.assertIn("error", body)
                self._assert_state("empty")
                for path in ROUTES:
                    self._assert_product(path, "empty")
        status, _, body = self._manage("PUT", raw_body=b'{"scenario":')
        self.assertEqual(status, 400, body)
        self.assertIn("error", body)
        self._assert_state("empty")
        for path in ROUTES:
            self._assert_product(path, "empty")
        self._assert_health()

    def test_global_scenarios_reuse_live_response_variant_management(self):
        endpoint = self.base_url + "/_mockdock/response-variants"
        variant_id = "managed-response"
        for path in ROUTES:
            status, _, body = request_json(endpoint, "POST", {
                "route_id": f"GET {path}",
                "variant": {"id": variant_id, "name": "既有管理入口创建", "status": 202,
                            "body": {"source": path}},
            })
            self.assertEqual(status, 201, body)
        state = self._assert_state(None)
        managed = next(entry for entry in state["scenarios"] if entry["id"] == variant_id)
        self.assertEqual(set(managed["routes"]), {f"GET {path}" for path in ROUTES})
        self._select(variant_id)
        for path, request_path in ROUTES.items():
            status, headers, body = request_json(self.base_url + request_path)
            self.assertEqual((status, body), (202, {"source": path}))
            self.assertEqual(headers["x-mockdock-scenario-id"], variant_id)

        status, _, body = request_json(endpoint, "PATCH", {
            "route_id": "GET /products", "variant_id": variant_id,
            "variant": {"status": 206, "body": {"source": "edited-live"}},
        })
        self.assertEqual(status, 200, body)
        status, _, body = request_json(self.base_url + "/products")
        self.assertEqual((status, body), (206, {"source": "edited-live"}))

        for path in reversed(ROUTES):
            status, _, body = request_json(endpoint, "PATCH", {
                "route_id": f"GET {path}", "variant_id": variant_id,
                "variant": {"enabled": False},
            })
            self.assertEqual(status, 200, body)
            self._assert_product(path, "success")
            self._assert_health()
        state = self._assert_state(variant_id)
        self.assertNotIn(variant_id, {entry["id"] for entry in state["scenarios"]})
        status, _, body = self._manage("PUT", {"scenario": variant_id})
        self.assertEqual(status, 400, body)
        self._assert_state(variant_id)
        status, _, listing = request_json(endpoint)
        self.assertEqual(status, 200)
        for route in listing["routes"]:
            self.assertEqual(route["selected"], "default" if route["id"] == "GET /health" else "success")


if __name__ == "__main__":
    unittest.main()
