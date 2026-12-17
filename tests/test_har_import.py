import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from mockdock.har_import.parser import parse_har
from mockdock.server import create_server


def har_entry(method, url, status, content_type, text=None, headers=None):
    return {
        "request": {
            "method": method,
            "url": url,
            "headers": headers or [],
        },
        "response": {
            "status": status,
            "headers": [{"name": "Content-Type", "value": content_type}],
            "content": {"mimeType": content_type, **({"text": text} if text is not None else {})},
        },
    }


class HarParserTest(unittest.TestCase):
    def test_empty_response_text_is_marked_as_missing_body(self):
        har = {
            "log": {
                "version": "1.2",
                "entries": [
                    har_entry(
                        "GET",
                        "http://127.0.0.1:9000/api/no-body",
                        204,
                        "application/json",
                        "",
                    )
                ],
            }
        }

        entry = parse_har(har)[0]

        self.assertFalse(entry["has_response_body"])
        self.assertFalse(entry["selectable"])
        self.assertIn("响应体", entry["reason"])

    def test_parses_json_queries_and_marks_missing_response_body(self):
        har = {
            "log": {
                "version": "1.2",
                "entries": [
                    har_entry(
                        "GET",
                        "http://127.0.0.1:9000/api/search?term=coffee&tag=light&tag=whole",
                        206,
                        "application/vnd.example+json",
                        '{"items":[{"id":1}],"term":"coffee"}',
                        [
                            {"name": "Authorization", "value": "Bearer test-secret"},
                            {"name": "Cookie", "value": "session=test-cookie"},
                        ],
                    ),
                    har_entry(
                        "GET",
                        "http://127.0.0.1:9000/api/no-body",
                        200,
                        "application/json",
                    ),
                ],
            }
        }
        har["log"]["entries"][0]["response"]["headers"][0]["value"] = (
            "application/vnd.example+json; charset=utf-8"
        )

        entries = parse_har(har)

        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["path"], "/api/search")
        self.assertEqual(entries[0]["query"], {"term": ["coffee"], "tag": ["light", "whole"]})
        self.assertEqual(entries[0]["status"], 206)
        self.assertEqual(
            entries[0]["content_type"],
            "application/vnd.example+json; charset=utf-8",
        )
        self.assertEqual(entries[0]["response_body"], {"items": [{"id": 1}], "term": "coffee"})
        self.assertTrue(entries[0]["selectable"])
        self.assertFalse(entries[1]["has_response_body"])
        self.assertFalse(entries[1]["selectable"])
        self.assertIn("响应体", entries[1]["reason"])
        serialized = json.dumps(entries, ensure_ascii=False)
        self.assertNotIn("test-secret", serialized)
        self.assertNotIn("test-cookie", serialized)

    def test_imports_and_replays_selected_routes_over_http(self):
        har = {
            "log": {
                "version": "1.2",
                "entries": [
                    har_entry(
                        "GET",
                        "http://127.0.0.1:9000/api/search?term=caf%C3%A9&tag=red&tag=green",
                        206,
                        "application/json",
                        '{"items":[{"id":"coffee-1"}],"term":"café"}',
                        [
                            {"name": "Authorization", "value": "Bearer private-test-token"},
                            {"name": "Cookie", "value": "session=private-test-cookie"},
                        ],
                    ),
                    har_entry(
                        "POST",
                        "http://127.0.0.1:9000/api/items?dry_run=1",
                        201,
                        "application/json",
                        '{"id":"item-2","created":true}',
                        [{"name": "Authorization", "value": "Bearer private-test-token"}],
                    ),
                    har_entry(
                        "GET",
                        "http://127.0.0.1:9000/api/message",
                        200,
                        "text/plain; charset=utf-8",
                        "café from HAR",
                    ),
                ],
            }
        }
        with tempfile.TemporaryDirectory() as directory:
            spec_path = Path(directory) / "openapi.json"
            spec_path.write_text(
                json.dumps(
                    {
                        "openapi": "3.0.0",
                        "info": {"title": "测试", "version": "1.0"},
                        "paths": {
                            "/base": {
                                "get": {
                                    "responses": {
                                        "200": {
                                            "description": "基础路由",
                                            "content": {"application/json": {"example": {"ok": True}}},
                                        }
                                    }
                                }
                            },
                            "/api/search": {
                                "get": {
                                    "responses": {
                                        "200": {
                                            "description": "已有 OpenAPI 路由",
                                            "content": {"application/json": {"example": {"fallback": True}}},
                                        }
                                    }
                                }
                            }
                        },
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            store_path = Path(directory) / "openapi.mockdock-har.json"
            server = create_server(spec_path, port=0, har_store_path=store_path)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base_url = f"http://127.0.0.1:{server.server_port}"

            try:
                preview_request = Request(
                    base_url + "/_mockdock/har/preview",
                    data=json.dumps({"har": har}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(preview_request) as response:
                    preview = json.load(response)
                preview_search = next(
                    entry for entry in preview["entries"] if entry["path"] == "/api/search"
                )
                self.assertEqual(preview_search["method"], "GET")
                self.assertEqual(
                    preview_search["query"], {"term": ["café"], "tag": ["red", "green"]}
                )
                self.assertEqual(preview_search["status"], 206)
                self.assertEqual(
                    preview_search["response_body"],
                    {"items": [{"id": "coffee-1"}], "term": "café"},
                )
                preview_message = next(
                    entry for entry in preview["entries"] if entry["path"] == "/api/message"
                )
                self.assertEqual(preview_message["body_type"], "text")
                self.assertTrue(preview_message["selectable"])
                preview_json = json.dumps(preview, ensure_ascii=False)
                self.assertNotIn("private-test-token", preview_json)
                self.assertNotIn("private-test-cookie", preview_json)

                request = Request(
                    base_url + "/_mockdock/har/import",
                    data=json.dumps({"har": har, "selected": [0, 1, 2]}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(request) as response:
                    imported = json.load(response)
                self.assertEqual(len(imported["routes"]), 3)
                self.assertEqual(imported["saved_to"], str(store_path))
                imported_json = json.dumps(imported, ensure_ascii=False)
                self.assertNotIn("private-test-token", imported_json)
                self.assertNotIn("private-test-cookie", imported_json)

                with urlopen(base_url + "/_mockdock/routes") as response:
                    route_response = json.load(response)
                    routes = route_response["routes"]
                search = next(
                    route for route in routes
                    if route["path"] == "/api/search" and route["is_har"]
                )
                self.assertEqual(search["match_method"], "GET")
                self.assertEqual(search["match_query"], {"term": ["café"], "tag": ["red", "green"]})
                self.assertEqual(search["status"], 206)
                self.assertEqual(
                    search["response_example"],
                    {"items": [{"id": "coffee-1"}], "term": "café"},
                )
                routes_json = json.dumps(route_response, ensure_ascii=False)
                self.assertNotIn("private-test-token", routes_json)
                self.assertNotIn("private-test-cookie", routes_json)

                query = urlencode({"term": "café", "tag": ["red", "green"]}, doseq=True)
                with urlopen(base_url + "/api/search?" + query) as response:
                    search_body = json.load(response)
                    self.assertEqual(response.status, 206)
                    self.assertEqual(response.headers.get("Content-Type"), "application/json")
                self.assertEqual(search_body, {"items": [{"id": "coffee-1"}], "term": "café"})

                post = Request(
                    base_url + "/api/items?dry_run=1",
                    data=b"",
                    method="POST",
                )
                with urlopen(post) as response:
                    created = json.load(response)
                    self.assertEqual(response.status, 201)
                self.assertEqual(created, {"id": "item-2", "created": True})

                with urlopen(base_url + "/api/message") as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(
                        response.headers.get("Content-Type"), "text/plain; charset=utf-8"
                    )
                    self.assertEqual(response.read().decode("utf-8"), "café from HAR")

                with self.assertRaises(HTTPError) as error:
                    urlopen(base_url + "/api/search?term=other&tag=red&tag=green")
                self.assertEqual(error.exception.code, 404)

                saved = json.loads(store_path.read_text(encoding="utf-8"))
                self.assertEqual(
                    saved["routes"],
                    [
                        {
                            "method": "GET",
                            "path": "/api/search",
                            "query": {"term": ["café"], "tag": ["red", "green"]},
                            "status": 206,
                            "content_type": "application/json",
                            "body_type": "json",
                            "response_body": {"items": [{"id": "coffee-1"}], "term": "café"},
                        },
                        {
                            "method": "POST",
                            "path": "/api/items",
                            "query": {"dry_run": ["1"]},
                            "status": 201,
                            "content_type": "application/json",
                            "body_type": "json",
                            "response_body": {"id": "item-2", "created": True},
                        },
                        {
                            "method": "GET",
                            "path": "/api/message",
                            "query": {},
                            "status": 200,
                            "content_type": "text/plain; charset=utf-8",
                            "body_type": "text",
                            "response_body": "café from HAR",
                        },
                    ],
                )
                saved_json = json.dumps(saved, ensure_ascii=False)
                self.assertNotIn("private-test-token", saved_json)
                self.assertNotIn("private-test-cookie", saved_json)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

            restored_server = create_server(spec_path, port=0, har_store_path=store_path)
            restored_thread = threading.Thread(target=restored_server.serve_forever, daemon=True)
            restored_thread.start()
            try:
                restored_query = urlencode(
                    {"term": "café", "tag": ["red", "green"]}, doseq=True
                )
                with urlopen(
                    f"http://127.0.0.1:{restored_server.server_port}/api/search?{restored_query}"
                ) as response:
                    self.assertEqual(response.status, 206)
                    self.assertEqual(json.load(response), {"items": [{"id": "coffee-1"}], "term": "café"})
                with urlopen(f"http://127.0.0.1:{restored_server.server_port}/api/message") as response:
                    self.assertEqual(response.headers.get("Content-Type"), "text/plain; charset=utf-8")
                    self.assertEqual(response.read().decode("utf-8"), "café from HAR")
            finally:
                restored_server.shutdown()
                restored_server.server_close()
                restored_thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
