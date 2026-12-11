"""通过导入 API 保存真实 OpenAPI 路由并发起 HTTP 请求。"""

import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from mockdock.server import make_server


class OpenAPIImportEndToEndSmokeTests(unittest.TestCase):
    def test_import_save_and_call_get_and_post_routes(self):
        example = Path(__file__).parents[1] / "examples" / "openapi-import.yaml"
        spec_text = example.read_text(encoding="utf-8")
        initial_document = {
            "openapi": "3.0.3",
            "info": {"title": "导入冒烟测试", "version": "1.0.0"},
            "paths": {
                "/health": {
                    "get": {
                        "responses": {
                            "200": {"description": "运行正常", "content": {"application/json": {"example": {"ok": True}}}}
                        }
                    }
                }
            },
        }
        with tempfile.TemporaryDirectory() as directory:
            spec_path = Path(directory) / "service.yaml"
            spec_path.write_text("openapi: 3.0.3\ninfo: {title: test, version: '1'}\npaths: {}\n", encoding="utf-8")
            server = make_server(initial_document, port=0, spec_path=spec_path)
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            base_url = f"http://127.0.0.1:{server.server_port}"

            def post_json(path, payload):
                request = Request(
                    base_url + path,
                    data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(request, timeout=5) as response:
                    return response.status, json.load(response)

            try:
                with urlopen(base_url + "/", timeout=5) as response:
                    page = response.read().decode("utf-8")
                self.assertIn("导入 OpenAPI", page)

                status, preview = post_json(
                    "/_mockdock/openapi/preview",
                    {"spec": spec_text, "filename": example.name},
                )
                self.assertEqual(status, 200)
                routes = preview["routes"]
                self.assertTrue(any(route["method"] == "GET" and route["path"] == "/api/books" for route in routes))
                self.assertTrue(any(route["method"] == "POST" and route["path"] == "/api/books" for route in routes))

                edited_response = {"items": [{"title": "导入后编辑的图书"}]}
                get_route = next(
                    route for route in routes
                    if route["method"] == "GET" and route["path"] == "/api/books"
                )
                get_route["status"] = 202
                get_route["response_example"] = edited_response

                conflict = dict(routes[0])
                conflict.update({"method": "GET", "path": "/health"})
                with self.assertRaises(HTTPError) as collision:
                    post_json("/_mockdock/openapi/import", {"routes": routes + [conflict]})
                self.assertEqual(collision.exception.code, 400)
                conflict_error = json.loads(collision.exception.read().decode("utf-8"))["error"]
                self.assertTrue(any("\u4e00" <= char <= "\u9fff" for char in conflict_error))

                status, saved = post_json("/_mockdock/openapi/import", {"routes": routes})
                self.assertEqual(status, 200)
                self.assertTrue(saved.get("routes"))

                with urlopen(base_url + "/api/books", timeout=5) as response:
                    self.assertEqual(response.status, 202)
                    self.assertEqual(json.load(response), edited_response)

                status, route_test = post_json(
                    "/_mockdock/try", {"method": "GET", "path": "/api/books"}
                )
                self.assertEqual(status, 200)
                self.assertEqual(route_test["status"], 202)
                self.assertEqual(route_test["body"], edited_response)

                request = Request(
                    base_url + "/api/books",
                    data=json.dumps({"title": "新书", "author": "李四"}, ensure_ascii=False).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(request, timeout=5) as response:
                    created = json.load(response)
                    self.assertEqual(response.status, 201)
                self.assertEqual(created["id"], "book-002")

                # 解析失败必须以中文错误返回给导入界面。
                with self.assertRaises(HTTPError) as failure:
                    post_json("/_mockdock/openapi/preview", {"spec": "{}", "filename": "错误.json"})
                self.assertEqual(failure.exception.code, 400)
                error = json.loads(failure.exception.read().decode("utf-8"))["error"]
                self.assertTrue(any("\u4e00" <= char <= "\u9fff" for char in error))
            finally:
                server.shutdown()
                server.server_close()
                worker.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
