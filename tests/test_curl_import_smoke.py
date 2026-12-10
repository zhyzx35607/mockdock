"""真实 HTTP 服务与 curl 导入的端到端烟测。"""

import json
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request, urlopen

from mockdock.server import create_server


def post_json(base_url, path, payload, method="POST"):
    request = Request(
        base_url + path,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method=method,
    )
    with urlopen(request, timeout=15) as response:
        return response.status, json.load(response)


def start_server(spec_path):
    server = create_server(spec_path, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread, f"http://127.0.0.1:{server.server_port}"


def stop_server(server, thread):
    server.shutdown()
    server.server_close()
    thread.join(timeout=3)


class CurlImportSmokeTest(unittest.TestCase):
    def test_imported_route_runs_through_curl_and_survives_restart(self):
        spec = {
            "openapi": "3.0.0",
            "info": {"title": "测试接口", "version": "1.0.0"},
            "paths": {
                "/existing": {
                    "get": {
                        "responses": {
                            "200": {
                                "description": "已有路由",
                                "content": {"application/json": {"example": {"ok": True}}},
                            }
                        }
                    }
                }
            },
        }
        command = """curl 'https://api.example.test/v1/orders?expand=items&tag=red&tag=blue&access_token=query-secret-sentinel' \\
  -H 'Accept: application/json' \\
  -H 'X-Request-Source: terminal' \\
  -H 'Authorization: Bearer curl-secret-sentinel' \\
  -H 'Content-Type: application/json' \\
  --data-raw '{"customer":"样例客户","quantity":2,"api_token":"body-secret-sentinel"}'"""
        edited_response = {"ok": True, "source": "curl 导入"}

        with tempfile.TemporaryDirectory() as directory:
            spec_path = Path(directory) / "openapi.json"
            spec_path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            server, thread, base_url = start_server(spec_path)
            try:
                status, preview = post_json(
                    base_url, "/_mockdock/curl/preview", {"command": command}
                )
                self.assertEqual(status, 200)
                request = preview["request"]
                self.assertEqual(request["method"], "POST")
                self.assertEqual(request["path"], "/v1/orders")
                self.assertEqual(
                    request["query"],
                    {
                        "expand": ["items"],
                        "tag": ["red", "blue"],
                        "access_token": ["query-secret-sentinel"],
                    },
                )
                self.assertEqual(request["headers"]["X-Request-Source"], "terminal")
                self.assertEqual(
                    request["headers"]["Authorization"], "Bearer curl-secret-sentinel"
                )
                self.assertEqual(
                    request["body"],
                    {
                        "customer": "样例客户",
                        "quantity": 2,
                        "api_token": "body-secret-sentinel",
                    },
                )

                status, created = post_json(base_url, "/_mockdock/routes", request)
                self.assertEqual(status, 201)
                self.assertEqual(created["route"]["path"], "/v1/orders")
                self.assertEqual(created["route"]["method"], "POST")

                saved_routes = json.loads(
                    spec_path.with_suffix(".curl-routes.json").read_text(encoding="utf-8")
                )
                self.assertEqual(
                    saved_routes,
                    {"routes": [{"method": "POST", "path": "/v1/orders"}]},
                )
                with urlopen(base_url + "/_mockdock/routes", timeout=15) as response:
                    route = next(
                        route
                        for route in json.load(response)["routes"]
                        if route["method"] == "POST" and route["path"] == "/v1/orders"
                    )
                self.assertTrue(route["is_curl"])
                route_json = json.dumps(route, ensure_ascii=False)
                for secret in (
                    "curl-secret-sentinel",
                    "query-secret-sentinel",
                    "body-secret-sentinel",
                ):
                    self.assertNotIn(secret, route_json)
                examples = route["request_examples"]
                self.assertEqual(
                    [item for item in examples["parameters"] if item["in"] == "query"],
                    [
                        {"name": "expand", "in": "query", "value": "items"},
                        {"name": "tag", "in": "query", "value": "red"},
                        {"name": "tag", "in": "query", "value": "blue"},
                    ],
                )
                self.assertEqual(examples["body"]["api_token"], "[已脱敏]")
                self.assertEqual(examples["body"]["customer"], "样例客户")
                self.assertNotIn(
                    "authorization",
                    [item["name"].lower() for item in examples["parameters"]],
                )

                with urlopen(base_url + "/_mockdock/response-variants", timeout=15) as response:
                    variants = json.load(response)["routes"]
                route_variants = next(
                    route for route in variants if route["id"] == "POST /v1/orders"
                )
                default_variant = route_variants["selected"]
                status, _ = post_json(
                    base_url,
                    "/_mockdock/response-variants",
                    {
                        "route_id": "POST /v1/orders",
                        "variant_id": default_variant,
                        "variant": {"status": 201, "body": edited_response},
                    },
                    method="PATCH",
                )
                self.assertEqual(status, 200)

                response = subprocess.run(
                    [
                        "curl",
                        "--silent",
                        "--show-error",
                        "--write-out",
                        "\\n%{http_code}",
                        base_url + "/v1/orders?expand=items&tag=red&tag=blue",
                        "-H",
                        "Accept: application/json",
                        "-H",
                        "X-Request-Source: terminal",
                        "-H",
                        "Content-Type: application/json",
                        "--data-raw",
                        '{"customer":"样例客户","quantity":2}',
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                body, status_line = response.stdout.rsplit("\n", 1)
                self.assertEqual(status_line, "201")
                self.assertEqual(json.loads(body), edited_response)
            finally:
                stop_server(server, thread)

            restored_server, restored_thread, restored_url = start_server(spec_path)
            try:
                response = subprocess.run(
                    [
                        "curl",
                        "--silent",
                        "--show-error",
                        "--write-out",
                        "\\n%{http_code}",
                        "--request",
                        "POST",
                        restored_url + "/v1/orders?expand=items&tag=red&tag=blue",
                        "-H",
                        "Accept: application/json",
                        "-H",
                        "X-Request-Source: terminal",
                        "-H",
                        "Content-Type: application/json",
                        "--data-raw",
                        '{"customer":"样例客户","quantity":2}',
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                body, status_line = response.stdout.rsplit("\n", 1)
                self.assertEqual(status_line, "201")
                self.assertEqual(json.loads(body), edited_response)
            finally:
                stop_server(restored_server, restored_thread)


if __name__ == "__main__":
    unittest.main()
