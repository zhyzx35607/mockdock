"""真实 Mock 服务的项目状态读写流程烟测。"""

import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request, urlopen

from mockdock.server import create_server


ROOT = Path(__file__).resolve().parents[1]
SPEC = """\
openapi: 3.0.3
info:
  title: 订单状态演示
  version: 1.0.0
paths:
  /orders:
    post:
      requestBody:
        content:
          application/json:
            schema:
              type: object
      responses:
        '201':
          description: 订单已创建
          content:
            application/json:
              example:
                created: true
  /orders/{order_id}:
    get:
      responses:
        '200':
          description: 订单状态
          content:
            application/json:
              example:
                status: not_found
"""


def request_json(url, method="GET", payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    with urlopen(request, timeout=3) as response:
        raw = response.read()
        return response.status, json.loads(raw) if raw else None


class StatefulScenariosSmokeTest(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory(dir=ROOT)
        self.spec_path = Path(self.tempdir.name) / "openapi.yaml"
        self.spec_path.write_text(SPEC, encoding="utf-8")
        self.server = create_server(self.spec_path, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.tempdir.cleanup()

    def _configure(self, route_id, *, writes=(), reads=()):
        status, result = request_json(
            self.base_url + "/_mockdock/stateful-scenarios",
            "PUT",
            {"route_id": route_id, "writes": list(writes), "reads": list(reads)},
        )
        self.assertEqual(status, 200)
        return result

    def test_create_query_manual_state_and_reset(self):
        self._configure(
            "POST /orders",
            writes=[{"key": "order.status", "value": "{{request.body.status}}"}],
        )
        self._configure(
            "GET /orders/{order_id}",
            reads=[{"key": "order.status", "as": "status"}],
        )

        status, initial = request_json(self.base_url + "/orders/order-001")
        self.assertEqual((status, initial), (200, {"status": "not_found"}))

        # 管理面板使用同一真实服务接口查看并手工修改项目状态。
        _, saved = request_json(
            self.base_url + "/_mockdock/state", "PUT", {"values": {"order.status": "manual"}}
        )
        self.assertEqual(saved["values"], {"order.status": "manual"})
        self.assertEqual(
            request_json(self.base_url + "/orders/order-001")[1],
            {"status": "manual"},
        )
        request_json(self.base_url + "/_mockdock/state/reset", "POST", {})
        self.assertEqual(
            request_json(self.base_url + "/orders/order-001")[1], initial
        )

        created_status, created = request_json(
            self.base_url + "/orders",
            "POST",
            {"status": "paid"},
        )
        self.assertEqual((created_status, created), (201, {"created": True}))
        self.assertEqual(
            request_json(self.base_url + "/_mockdock/state")[1]["values"],
            {"order.status": "paid"},
        )
        self.assertEqual(
            request_json(self.base_url + "/orders/order-001")[1],
            {"status": "paid"},
        )

        request_json(self.base_url + "/_mockdock/state/reset", "POST", {})
        self.assertEqual(
            request_json(self.base_url + "/orders/order-001")[1], initial
        )


if __name__ == "__main__":
    unittest.main()
