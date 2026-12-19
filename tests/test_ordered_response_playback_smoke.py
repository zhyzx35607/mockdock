"""真实 Mock 服务的路由级响应顺序播放烟测。"""

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from mockdock.server import create_server


ROOT = Path(__file__).resolve().parents[1]
SPEC = """\
openapi: 3.0.3
info:
  title: 订单轮询演示
  version: 1.0.0
paths:
  /orders/{order_id}:
    get:
      responses:
        '200':
          description: 默认订单状态
          content:
            application/json:
              example:
                status: processing
  /users/{user_id}:
    get:
      responses:
        '200':
          description: 默认用户状态
          content:
            application/json:
              example:
                status: pending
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
        response = urlopen(request, timeout=2)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        return response.status, json.loads(raw) if raw else None


class OrderedResponsePlaybackSmokeTest(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory(dir=ROOT)
        self.spec_path = Path(self.tempdir.name) / "openapi.yaml"
        self.spec_path.write_text(SPEC, encoding="utf-8")
        self.har_store_path = Path(self.tempdir.name) / "har-routes.json"
        self.server = create_server(
            self.spec_path, port=0, har_store_path=self.har_store_path
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.route_id = "GET /orders/{order_id}"
        self.processing_id = self._create_variant(
            "processing", 202, {"status": "processing"}
        )
        self.success_id = self._create_variant("success", 200, {"status": "success"})

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.tempdir.cleanup()

    def _create_variant(self, variant_id, status, body, route_id=None):
        code, result = request_json(
            self.base_url + "/_mockdock/response-variants",
            "POST",
            {
                "route_id": route_id or self.route_id,
                "variant": {
                    "id": variant_id,
                    "name": variant_id,
                    "status": status,
                    "headers": {},
                    "body": body,
                },
            },
        )
        self.assertEqual(code, 201)
        return result["variant"]["id"]

    def _configure(self, mode):
        self._configure_route(
            self.route_id,
            [
                {"variant_id": self.processing_id, "repeat": 2},
                {"variant_id": self.success_id, "repeat": 1},
            ],
            mode,
        )

    def _configure_route(self, route_id, steps, mode):
        code, result = request_json(
            self.base_url + "/_mockdock/ordered-response-playback",
            "PUT",
            {
                "route_id": route_id,
                "steps": steps,
                "mode": mode,
            },
        )
        self.assertEqual(code, 200)
        self.assertEqual(result["mode"], mode)

    def _state(self):
        return self._state_for_route(self.route_id)

    def _state_for_route(self, route_id):
        code, result = request_json(
            self.base_url + "/_mockdock/ordered-response-playback"
        )
        self.assertEqual(code, 200)
        return next(item for item in result["routes"] if item["id"] == route_id)

    def _request_and_assert_progress(
        self,
        expected_status,
        expected_body,
        step,
        requests_in_step,
        total_requests,
        order_id="order-001",
    ):
        code, body = request_json(self.base_url + f"/orders/{order_id}")
        self.assertEqual((code, body), (expected_status, expected_body))
        state = self._state()
        self.assertEqual(state["current_step"], step)
        if requests_in_step is not None:
            self.assertEqual(state["requests_in_step"], requests_in_step)
        self.assertEqual(state["total_requests"], total_requests)
        return state

    def test_hold_loop_reset_and_live_progress(self):
        self._configure("hold")
        processing = {"status": "processing"}
        success = {"status": "success"}

        self._request_and_assert_progress(202, processing, 1, 1, 1, "order-001")
        # 路径参数不同，但仍属于同一个 OpenAPI 路由播放序列。
        self._request_and_assert_progress(202, processing, 1, 2, 2, "order-002")
        self._request_and_assert_progress(200, success, 2, 1, 3)
        held = self._request_and_assert_progress(200, success, 2, None, 4)
        self.assertTrue(held["held"])

        self._configure("loop")
        loop_responses = (
            (202, processing, 1, 1),
            (202, processing, 1, 2),
            (200, success, 2, 1),
            (202, processing, 1, 1),
        )
        for total_requests, expected in enumerate(loop_responses, start=1):
            status, body, step, requests_in_step = expected
            self._request_and_assert_progress(
                status, body, step, requests_in_step, total_requests
            )

        code, result = request_json(
            self.base_url + "/_mockdock/ordered-response-playback/reset",
            "POST",
            {"route_id": self.route_id},
        )
        self.assertEqual(code, 200)
        self.assertEqual(result["total_requests"], 0)
        self.assertEqual(result["current_step"], 1)

        reset_state = self._request_and_assert_progress(202, processing, 1, 1, 1)
        self.assertFalse(reset_state["held"])

    def test_progress_is_independent_between_routes(self):
        user_route_id = "GET /users/{user_id}"
        pending_id = self._create_variant(
            "pending", 202, {"status": "pending"}, user_route_id
        )
        active_id = self._create_variant(
            "active", 200, {"status": "active"}, user_route_id
        )
        self._configure_route(
            self.route_id,
            [
                {"variant_id": self.processing_id, "repeat": 2},
                {"variant_id": self.success_id, "repeat": 1},
            ],
            "hold",
        )
        self._configure_route(
            user_route_id,
            [
                {"variant_id": active_id, "repeat": 1},
                {"variant_id": pending_id, "repeat": 1},
            ],
            "hold",
        )

        code, body = request_json(self.base_url + "/orders/order-001")
        self.assertEqual((code, body), (202, {"status": "processing"}))
        self.assertEqual(self._state()["total_requests"], 1)

        code, body = request_json(self.base_url + "/users/user-001")
        self.assertEqual((code, body), (200, {"status": "active"}))
        self.assertEqual(self._state_for_route(user_route_id)["total_requests"], 1)
        self.assertEqual(self._state()["total_requests"], 1)

        code, body = request_json(self.base_url + "/orders/order-002")
        self.assertEqual((code, body), (202, {"status": "processing"}))
        order_state = self._state()
        self.assertEqual(order_state["current_step"], 1)
        self.assertEqual(order_state["requests_in_step"], 2)
        self.assertEqual(order_state["total_requests"], 2)
        user_state = self._state_for_route(user_route_id)
        self.assertEqual(user_state["current_step"], 1)
        self.assertEqual(user_state["total_requests"], 1)

        code, body = request_json(self.base_url + "/users/user-002")
        self.assertEqual((code, body), (202, {"status": "pending"}))
        user_state = self._state_for_route(user_route_id)
        self.assertEqual(user_state["current_step"], 2)
        self.assertEqual(user_state["total_requests"], 2)
        self.assertEqual(self._state()["total_requests"], 2)

    def test_playback_cursors_are_independent_across_service_instances(self):
        self._configure("hold")
        playback_config = self.spec_path.with_suffix(
            ".response-variants.ordered-response-playback.json"
        )
        self.assertTrue(playback_config.is_file())

        second_server = create_server(
            self.spec_path,
            port=0,
            har_store_path=Path(self.tempdir.name) / "second-har-routes.json",
        )
        second_thread = threading.Thread(
            target=second_server.serve_forever, daemon=True
        )
        second_thread.start()
        second_base_url = (
            f"http://127.0.0.1:{second_server.server_address[1]}"
        )

        try:
            code, body = request_json(self.base_url + "/orders/order-001")
            self.assertEqual((code, body), (202, {"status": "processing"}))
            self.assertEqual(self._state()["total_requests"], 1)

            code, listing = request_json(
                second_base_url + "/_mockdock/ordered-response-playback"
            )
            self.assertEqual(code, 200)
            second_state = next(
                item for item in listing["routes"] if item["id"] == self.route_id
            )
            self.assertEqual(second_state["total_requests"], 0)
            self.assertEqual(second_state["current_step"], 1)

            code, body = request_json(second_base_url + "/orders/order-002")
            self.assertEqual((code, body), (202, {"status": "processing"}))
            self.assertEqual(self._state_for_route(self.route_id)["total_requests"], 1)

            code, body = request_json(self.base_url + "/orders/order-003")
            self.assertEqual((code, body), (202, {"status": "processing"}))
            code, body = request_json(self.base_url + "/orders/order-004")
            self.assertEqual((code, body), (200, {"status": "success"}))
            self.assertEqual(self._state()["total_requests"], 3)

            code, body = request_json(second_base_url + "/orders/order-005")
            self.assertEqual((code, body), (202, {"status": "processing"}))
            code, listing = request_json(
                second_base_url + "/_mockdock/ordered-response-playback"
            )
            self.assertEqual(code, 200)
            second_state = next(
                item for item in listing["routes"] if item["id"] == self.route_id
            )
            self.assertEqual(second_state["current_step"], 1)
            self.assertEqual(second_state["requests_in_step"], 2)
            self.assertEqual(second_state["total_requests"], 2)
            self.assertEqual(self._state()["total_requests"], 3)
        finally:
            second_server.shutdown()
            second_server.server_close()
            second_thread.join(timeout=2)

    def test_har_route_keeps_its_saved_response_when_playback_is_configured(self):
        self._configure("hold")
        har = {
            "log": {
                "version": "1.2",
                "entries": [
                    {
                        "request": {
                            "method": "GET",
                            "url": "http://example.test/har-jobs/7?state=recent",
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
                                "text": '{"status":"archived"}',
                            },
                        },
                    }
                ],
            }
        }
        code, imported = request_json(
            self.base_url + "/_mockdock/har/import",
            "POST",
            {"har": har, "selected": [0]},
        )
        self.assertEqual(code, 200)
        self.assertEqual(imported["routes"][0]["status"], 206)

        code, body = request_json(
            self.base_url + "/har-jobs/7?state=recent"
        )
        self.assertEqual((code, body), (206, {"status": "archived"}))
        self.assertEqual(self._state()["total_requests"], 0)

        # HAR 路由不注册到变体或播放存储；OpenAPI 路由仍正常推进。
        state = self._request_and_assert_progress(202, {"status": "processing"}, 1, 1, 1)
        self.assertEqual(state["total_requests"], 1)

    def test_playback_precedes_rules_and_explicit_choices_do_not_advance(self):
        rules_endpoint = self.base_url + "/_mockdock/request-response-rules"
        code, _ = request_json(
            rules_endpoint,
            "PUT",
            {
                "route_id": self.route_id,
                "rules": [
                    {
                        "id": "always-processing",
                        "name": "始终处理中",
                        "enabled": True,
                        "response_variant_id": self.processing_id,
                        "conditions": [],
                    }
                ],
                "default_response_id": self.processing_id,
            },
        )
        self.assertEqual(code, 200)
        code, _ = request_json(
            self.base_url + "/_mockdock/ordered-response-playback",
            "PUT",
            {
                "route_id": self.route_id,
                "steps": [
                    {"variant_id": self.success_id, "repeat": 1},
                    {"variant_id": self.processing_id, "repeat": 1},
                ],
                "mode": "hold",
            },
        )
        self.assertEqual(code, 200)

        # 配置的路由序列优先于命中的规则。
        code, body = request_json(self.base_url + "/orders/order-002")
        self.assertEqual((code, body), (200, {"status": "success"}))
        state = self._state()
        self.assertEqual(state["total_requests"], 1)
        self.assertEqual(state["current_step"], 1)

        # 单次显式选择变体或场景不消耗播放步骤。
        for selector in ("__mockdock_variant", "__scenario"):
            code, body = request_json(
                self.base_url + f"/orders/order-002?{selector}=processing"
            )
            self.assertEqual((code, body), (202, {"status": "processing"}))
            self.assertEqual(self._state()["total_requests"], 1)

        code, body = request_json(self.base_url + "/orders/order-002")
        self.assertEqual((code, body), (202, {"status": "processing"}))
        state = self._state()
        self.assertEqual(state["total_requests"], 2)
        self.assertTrue(state["completed"])

        code, log = request_json(self.base_url + "/_mockdock/request-log")
        self.assertEqual(code, 200)
        playback_entry = max(
            (entry for entry in log["requests"] if entry.get("path") == "/orders/order-002"),
            key=lambda entry: entry["id"],
        )
        self.assertEqual(playback_entry["response_variant_id"], self.processing_id)
        self.assertEqual(playback_entry["ordered_playback_step"], 2)
        self.assertEqual(playback_entry["ordered_playback_step_total"], 2)
        self.assertEqual(playback_entry["ordered_playback_request_in_step"], 1)
        self.assertEqual(playback_entry["ordered_playback_mode"], "hold")

    def test_default_rules_and_latency_survive_playback_configuration_and_clear(self):
        code, listing = request_json(
            self.base_url + "/_mockdock/ordered-response-playback"
        )
        self.assertEqual(code, 200)
        state = next(item for item in listing["routes"] if item["id"] == self.route_id)
        self.assertFalse(state["configured"])
        self.assertEqual(state["steps"], [])
        self.assertIsNone(state["current_step"])
        self.assertEqual(state["total_requests"], 0)

        code, body = request_json(self.base_url + "/orders/order-003")
        self.assertEqual((code, body), (200, {"status": "processing"}))

        code, _ = request_json(
            self.base_url + "/_mockdock/response-variants",
            "PATCH",
            {
                "route_id": self.route_id,
                "variant_id": self.processing_id,
                "variant": {"latency_ms": 120},
            },
        )
        self.assertEqual(code, 200)

        rules_endpoint = self.base_url + "/_mockdock/request-response-rules"
        code, _ = request_json(
            rules_endpoint,
            "PUT",
            {
                "route_id": self.route_id,
                "rules": [
                    {
                        "id": "ready-order",
                        "name": "已就绪订单",
                        "enabled": True,
                        "response_variant_id": self.success_id,
                        "conditions": [
                            {
                                "source": "header",
                                "key": "X-Order-State",
                                "op": "equals",
                                "value": "ready",
                            }
                        ],
                    }
                ],
                "default_response_id": self.processing_id,
            },
        )
        self.assertEqual(code, 200)

        started = time.perf_counter()
        code, body = request_json(self.base_url + "/orders/order-003")
        elapsed = time.perf_counter() - started
        self.assertEqual((code, body), (202, {"status": "processing"}))
        self.assertGreaterEqual(elapsed, 0.1)
        code, body = request_json(
            self.base_url + "/orders/order-003",
            headers={"X-Order-State": "ready"},
        )
        self.assertEqual((code, body), (200, {"status": "success"}))

        state = self._state()
        self.assertFalse(state["configured"])
        self.assertEqual(state["total_requests"], 0)

        self._configure("hold")
        started = time.perf_counter()
        code, body = request_json(
            self.base_url + "/orders/order-003",
            headers={"X-Order-State": "ready"},
        )
        elapsed = time.perf_counter() - started
        self.assertEqual((code, body), (202, {"status": "processing"}))
        self.assertGreaterEqual(elapsed, 0.1)
        state = self._state()
        self.assertEqual(state["current_step"], 1)
        self.assertEqual(state["requests_in_step"], 1)
        self.assertEqual(state["total_requests"], 1)
        self._request_and_assert_progress(202, {"status": "processing"}, 1, 2, 2)
        self._request_and_assert_progress(200, {"status": "success"}, 2, 1, 3)

        code, state = request_json(
            self.base_url + "/_mockdock/ordered-response-playback",
            "DELETE",
            {"route_id": self.route_id},
        )
        self.assertEqual(code, 200)
        self.assertFalse(state["configured"])
        self.assertEqual(state["steps"], [])
        self.assertIsNone(state["current_step"])
        self.assertEqual(state["total_requests"], 0)

        started = time.perf_counter()
        code, body = request_json(self.base_url + "/orders/order-003")
        elapsed = time.perf_counter() - started
        self.assertEqual((code, body), (202, {"status": "processing"}))
        self.assertGreaterEqual(elapsed, 0.1)
        code, body = request_json(
            self.base_url + "/orders/order-003",
            headers={"X-Order-State": "ready"},
        )
        self.assertEqual((code, body), (200, {"status": "success"}))
        self.assertEqual(self._state()["total_requests"], 0)

    def test_management_api_rejects_invalid_steps_and_unknown_routes(self):
        endpoint = self.base_url + "/_mockdock/ordered-response-playback"
        invalid_payloads = [
            {"route_id": self.route_id, "steps": [], "mode": "hold"},
            {
                "route_id": self.route_id,
                "steps": [{"repeat": 1}],
                "mode": "hold",
            },
            {
                "route_id": self.route_id,
                "steps": ["not-an-object"],
                "mode": "hold",
            },
            {
                "route_id": self.route_id,
                "steps": [{"variant_id": self.processing_id, "repeat": 0}],
                "mode": "hold",
            },
            {
                "route_id": self.route_id,
                "steps": [{"variant_id": self.processing_id, "repeat": True}],
                "mode": "hold",
            },
            {
                "route_id": self.route_id,
                "steps": [{"variant_id": self.processing_id}],
                "mode": "unsupported",
            },
        ]
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                code, _ = request_json(endpoint, "PUT", payload)
                self.assertEqual(code, 400)

        unknown_route = {"route_id": "GET /missing"}
        for path, method in (
            (endpoint, "PUT"),
            (endpoint, "DELETE"),
            (endpoint + "/reset", "POST"),
        ):
            with self.subTest(path=path, method=method):
                payload = {
                    **unknown_route,
                    "steps": [{"variant_id": self.processing_id}],
                    "mode": "hold",
                } if method == "PUT" else unknown_route
                code, _ = request_json(path, method, payload)
                self.assertEqual(code, 404)


if __name__ == "__main__":
    unittest.main()
