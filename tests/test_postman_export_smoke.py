"""真实 Mock HTTP 服务的 Postman 导出烟测。"""

import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

from mockdock.postman_export import export_collection
from mockdock.server import create_server


def _send_collection_request(item):
    request_data = item["request"]
    body = request_data.get("body", {})
    raw_body = body.get("raw")
    request = Request(
        request_data["url"]["raw"],
        data=raw_body.encode("utf-8") if raw_body is not None else None,
        headers={header["key"]: header["value"] for header in request_data["header"]},
        method=request_data["method"],
    )
    with urlopen(request, timeout=3) as response:
        return response.status, json.load(response)


class PostmanExportSmokeTest(unittest.TestCase):
    def test_selection_normalizes_method_but_preserves_path_case(self):
        routes = [{"method": "GET", "path": "/Users"}, {"method": "GET", "path": "/users"}]
        collection = export_collection(routes, "大小写选择", "http://127.0.0.1:8000", route_ids=["gEt /Users"])
        self.assertEqual([item["request"]["url"]["path"] for item in collection["item"]], [["Users"]])

    def test_exported_collection_is_usable_and_reports_invalid_selection(self):
        spec = {
            "openapi": "3.0.0",
            "info": {"title": "导出烟测", "version": "1.0.0"},
            "paths": {
                "/api/widgets": {
                    "get": {
                        "summary": "查询部件",
                        "parameters": [{
                            "name": "q",
                            "in": "query",
                            "schema": {"type": "string"},
                            "example": "蓝色部件",
                        }],
                        "responses": {"200": {"description": "成功", "content": {
                            "application/json": {"example": {"items": [{"id": "w-1"}]}}
                        }}},
                    },
                    "post": {
                        "summary": "创建部件",
                        "requestBody": {"required": True, "content": {
                            "application/json": {"example": {"name": "新部件"}}
                        }},
                        "responses": {"201": {"description": "已创建", "content": {
                            "application/json": {"example": {"id": "w-2", "name": "新部件"}}
                        }}},
                    },
                }
            },
        }

        with tempfile.TemporaryDirectory() as directory:
            spec_path = Path(directory) / "openapi.json"
            spec_path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            server = create_server(spec_path, port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base_url = f"http://127.0.0.1:{server.server_port}"

            def post(payload):
                request = Request(
                    base_url + "/_mockdock/postman-export",
                    data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(request, timeout=3) as response:
                    return response.status, json.load(response)

            try:
                status, collection = post({
                    "collection_name": "部件接口",
                    "base_url": base_url,
                    "include_responses": True,
                })
                self.assertEqual(status, 200)
                self.assertEqual(collection["info"]["schema"], "https://schema.getpostman.com/json/collection/v2.1.0/collection.json")
                self.assertEqual(collection["info"]["name"], "部件接口")
                collection_path = Path(directory) / "widgets.postman_collection.json"
                collection_path.write_text(json.dumps(collection, ensure_ascii=False), encoding="utf-8")
                imported_collection = json.loads(collection_path.read_text(encoding="utf-8"))
                by_method = {item["request"]["method"]: item for item in imported_collection["item"]}

                get_item = by_method["GET"]
                raw_url = get_item["request"]["url"]["raw"]
                self.assertEqual(parse_qs(urlsplit(raw_url).query), {"q": ["蓝色部件"]})
                self.assertEqual(get_item["response"][0]["code"], 200)
                self.assertEqual(json.loads(get_item["response"][0]["body"]), {"items": [{"id": "w-1"}]})
                get_status, get_body = _send_collection_request(get_item)
                self.assertEqual(get_status, 200)
                self.assertEqual(get_body, {"items": [{"id": "w-1"}]})

                post_item = by_method["POST"]
                self.assertEqual(json.loads(post_item["request"]["body"]["raw"]), {"name": "新部件"})
                self.assertEqual(post_item["response"][0]["code"], 201)
                self.assertEqual(json.loads(post_item["response"][0]["body"]), {"id": "w-2", "name": "新部件"})
                post_status, post_body = _send_collection_request(post_item)
                self.assertEqual(post_status, 201)
                self.assertEqual(post_body, {"id": "w-2", "name": "新部件"})

                _, selected = post({
                    "collection_name": "筛选集合",
                    "base_url": base_url,
                    "include_responses": False,
                    "route_ids": ["gEt /api/widgets"],
                })
                self.assertEqual([item["request"]["method"] for item in selected["item"]], ["GET"])
                self.assertNotIn("response", selected["item"][0])

                with self.assertRaises(HTTPError) as error:
                    post({"base_url": base_url, "route_ids": ["DELETE /missing"]})
                self.assertEqual(error.exception.code, 404)
                self.assertIn("所选路由不存在", error.exception.read().decode("utf-8"))
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
