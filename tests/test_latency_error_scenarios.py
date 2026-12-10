"""Real HTTP smoke test for editable latency and error responses."""

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import unquote, urlencode
from urllib.request import Request, urlopen

from mockdock.server import create_server


ROOT = Path(__file__).resolve().parents[1]
SPEC = """\
openapi: 3.0.3
info:
  title: 场景测试
  version: 1.0.0
paths:
  /health:
    get:
      responses:
        '200':
          description: 正常响应
          content:
            application/json:
              example: {ok: true}
"""


def request(url, method="GET", payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    try:
        response = urlopen(req, timeout=3)
    except HTTPError as error:
        response = error
    with response:
        return response.status, response.headers, response.read()


class LatencyErrorScenarioSmokeTest(unittest.TestCase):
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

    def manage(self, method, payload=None, selected=False):
        path = "/_mockdock/response-variants"
        if selected:
            path += "/selected"
        return request(self.base_url + path, method, payload)

    def test_normal_delayed_and_text_error_scenarios_over_http(self):
        status, headers, body = request(self.base_url + "/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"ok": True})

        slow = {
            "id": "slow",
            "name": "慢响应",
            "status": 200,
            "headers": {"X-Test-Scene": "slow"},
            "body": {"ok": True, "mode": "slow"},
            "latency_ms": 250,
            "enabled": True,
        }
        status, _, _ = self.manage(
            "POST", {"route_id": "GET /health", "variant": slow}
        )
        self.assertEqual(status, 201)
        started = time.monotonic()
        status, headers, body = request(
            self.base_url + "/health?" + urlencode({"__scenario": "slow"})
        )
        elapsed = time.monotonic() - started
        self.assertGreaterEqual(elapsed, 0.20)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), slow["body"])
        self.assertEqual(headers.get("X-Test-Scene"), "slow")
        self.assertEqual(unquote(headers.get("X-Mockdock-Scenario-Name", "")), "慢响应")
        self.assertEqual(headers.get("X-Mockdock-Scenario-Id"), "slow")

        error = {
            "id": "upstream-error",
            "name": "上游故障",
            "status": 503,
            "headers": {"Retry-After": "2"},
            "body": "暂时无法连接上游服务",
            "body_type": "text",
            "latency_ms": 0,
            "enabled": True,
        }
        status, _, _ = self.manage(
            "POST", {"route_id": "GET /health", "variant": error}
        )
        self.assertEqual(status, 201)
        status, headers, body = request(
            self.base_url + "/health?" + urlencode({"__scenario": error["id"]})
        )
        self.assertEqual(status, 503)
        self.assertEqual(body.decode("utf-8"), error["body"])
        self.assertTrue(headers.get("Content-Type", "").startswith("text/plain"))
        self.assertEqual(headers.get("Retry-After"), "2")
        self.assertEqual(unquote(headers.get("X-Mockdock-Scenario-Name", "")), "上游故障")
        self.assertEqual(headers.get("X-Mockdock-Scenario-Id"), "upstream-error")

        status, _, _ = self.manage(
            "PUT",
            {"route_id": "GET /health", "variant_id": error["id"]},
            selected=True,
        )
        self.assertEqual(status, 200)
        status, _, body = request(self.base_url + "/health")
        self.assertEqual(status, 503)
        self.assertEqual(body.decode("utf-8"), error["body"])

        status, _, _ = self.manage(
            "PUT",
            {"route_id": "GET /health", "variant_id": "default"},
            selected=True,
        )
        self.assertEqual(status, 200)
        status, _, body = request(self.base_url + "/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"ok": True})


if __name__ == "__main__":
    unittest.main()
