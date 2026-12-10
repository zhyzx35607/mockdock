"""真实 Mock 服务的路由级响应顺序播放烟测。"""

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
        return response.status, json.loads(raw) if raw else None


class OrderedResponsePlaybackSmokeTest(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory(dir=ROOT)
        self.spec_path = Path(self.tempdir.name) / "openapi.yaml"
        self.spec_path.write_text(SPEC, encoding="utf-8")
        self.server = create_server(self.spec_path, port=0)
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

    def _create_variant(self, variant_id, status, body):
        code, result = request_json(
            self.base_url + "/_mockdock/response-variants",
            "POST",
            {
                "route_id": self.route_id,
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
        code, result = request_json(
            self.base_url + "/_mockdock/ordered-response-playback",
            "PUT",
            {
                "route_id": self.route_id,
                "steps": [
                    {"variant_id": self.processing_id, "repeat": 2},
                    {"variant_id": self.success_id, "repeat": 1},
                ],
                "mode": mode,
            },
        )
        self.assertEqual(code, 200)
        self.assertEqual(result["mode"], mode)

    def _state(self):
        code, result = request_json(
            self.base_url + "/_mockdock/ordered-response-playback"
        )
        self.assertEqual(code, 200)
        return next(item for item in result["routes"] if item["id"] == self.route_id)

    def _request_and_assert_progress(
        self, expected_status, expected_body, step, requests_in_step, total_requests
    ):
        code, body = request_json(self.base_url + "/orders/order-001")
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

        self._request_and_assert_progress(202, processing, 1, 1, 1)
        self._request_and_assert_progress(202, processing, 1, 2, 2)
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


if __name__ == "__main__":
    unittest.main()
