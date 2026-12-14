"""通过真实 HTTP 验证 OpenAPI 导入冲突、持久化和失败回滚。"""

from contextlib import contextmanager
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from mockdock.server import create_server


@contextmanager
def running_server(spec_path):
    server = create_server(spec_path)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)


def request_json(base_url, path, payload=None):
    request = Request(
        base_url + path,
        data=json.dumps(payload).encode("utf-8") if payload is not None else None,
        headers={"Content-Type": "application/json"},
    )
    try:
        response = urlopen(request, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        return response.status, json.load(response)


def imported_route(path, body=None, method="GET", status=200):
    return {
        "method": method,
        "path": path,
        "response_example": body if body is not None else {"path": path},
        "status": status,
    }


class OpenAPIImportConflictTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.spec_path = Path(directory.name) / "service.yaml"
        self.write_document({
            "/health": {"get": {"responses": {"200": {"description": "ok"}}}},
        })

    def write_document(self, paths):
        self.spec_path.write_text(
            json.dumps({"openapi": "3.0.3", "info": {"title": "test", "version": "1"}, "paths": paths}),
            encoding="utf-8",
        )

    def test_existing_routes_reject_equivalent_templates_and_trailing_slashes(self):
        self.write_document({
            "/items/{id}": {"get": {"responses": {"200": {"description": "ok"}}}},
            "/magazines/": {"get": {"responses": {"200": {"description": "ok"}}}},
        })
        with running_server(self.spec_path) as base_url:
            status, _ = request_json(
                base_url, "/_mockdock/openapi/import", {"routes": [imported_route("/books")]}
            )
            self.assertEqual(status, 200)
            for path in ("/items/{name}", "/items/{name}/", "/magazines", "/books/", "/books"):
                with self.subTest(path=path):
                    status, payload = request_json(
                        base_url, "/_mockdock/openapi/import", {"routes": [imported_route(path)]}
                    )
                    self.assertEqual(status, 400)
                    self.assertIn("路由已存在", payload["error"])
            status, payload = request_json(base_url, "/_mockdock/routes")
            self.assertEqual(status, 200)
            self.assertEqual(
                {route["path"] for route in payload["routes"]},
                {"/items/{id}", "/magazines/", "/books"},
            )

    def test_batch_conflicts_are_rejected_without_registering_routes(self):
        pairs = (
            ("/items/{id}", "/items/{name}"),
            ("/books", "/books/"),
            ("/items/{id}", "/items/{name}/"),
            ("/files/{id}.json", "/files/{name}.json"),
        )
        with running_server(self.spec_path) as base_url:
            for paths in pairs:
                with self.subTest(paths=paths):
                    status, payload = request_json(
                        base_url,
                        "/_mockdock/openapi/import",
                        {"routes": [imported_route(path) for path in paths]},
                    )
                    self.assertEqual(status, 400)
                    self.assertIn("重复", payload["error"])
                    _, listed = request_json(base_url, "/_mockdock/routes")
                    self.assertEqual(
                        {(route["method"], route["path"]) for route in listed["routes"]},
                        {("GET", "/health")},
                    )

    def test_distinct_methods_and_static_paths_coexist_with_static_priority(self):
        routes = [
            imported_route("/items/{id}", {"source": "template"}),
            imported_route("/items/special", {"source": "static"}),
            imported_route("/items/{name}/", {"source": "post"}, method="POST", status=201),
        ]
        with running_server(self.spec_path) as base_url:
            status, _ = request_json(base_url, "/_mockdock/openapi/import", {"routes": routes})
            self.assertEqual(status, 200)
            self.assertEqual(request_json(base_url, "/items/special"), (200, {"source": "static"}))
            self.assertEqual(request_json(base_url, "/items/123"), (200, {"source": "template"}))
            self.assertEqual(request_json(base_url, "/items/123/", {}), (201, {"source": "post"}))
            status, _ = request_json(
                base_url,
                "/_mockdock/openapi/import",
                {"routes": [imported_route("/items/another", {"source": "another"})]},
            )
            self.assertEqual(status, 200)
            self.assertEqual(request_json(base_url, "/items/another"), (200, {"source": "another"}))

    def test_loading_saved_routes_skips_equivalent_routes(self):
        self.write_document({
            "/items/{id}": {"get": {"responses": {"200": {"description": "ok"}}}},
            "/books": {"get": {"responses": {"200": {"description": "ok"}}}},
        })
        saved_routes = [
            imported_route("/items/{name}"),
            imported_route("/books/"),
            imported_route("/saved/{id}", {"source": "first"}),
            imported_route("/saved/{name}/", {"source": "duplicate"}),
            imported_route("/saved/static", {"source": "static"}),
            imported_route("/items/{name}", {"source": "post"}, method="POST"),
        ]
        self.spec_path.with_suffix(".openapi-import.json").write_text(
            json.dumps({"routes": saved_routes}), encoding="utf-8"
        )
        with running_server(self.spec_path) as base_url:
            status, payload = request_json(base_url, "/_mockdock/routes")
            self.assertEqual(status, 200)
            self.assertEqual(
                {(route["method"], route["path"]) for route in payload["routes"]},
                {
                    ("GET", "/items/{id}"), ("GET", "/books"), ("GET", "/saved/{id}"),
                    ("GET", "/saved/static"), ("POST", "/items/{name}"),
                },
            )
            self.assertEqual(request_json(base_url, "/saved/123"), (200, {"source": "first"}))
            self.assertEqual(request_json(base_url, "/saved/static"), (200, {"source": "static"}))
            self.assertEqual(request_json(base_url, "/items/123", {}), (200, {"source": "post"}))

    def test_imported_routes_are_callable_after_restarting_with_same_store(self):
        routes = [
            imported_route("/persisted/{id}", {"restored": True}, status=202),
            imported_route("/persisted", {"created": True}, method="POST", status=201),
        ]
        with running_server(self.spec_path) as base_url:
            status, payload = request_json(base_url, "/_mockdock/openapi/import", {"routes": routes})
            self.assertEqual(status, 200)
            self.assertEqual(payload["saved_to"], str(self.spec_path.with_suffix(".openapi-import.json")))
            self.assertEqual(request_json(base_url, "/persisted/123"), (202, {"restored": True}))
        with running_server(self.spec_path) as base_url:
            self.assertEqual(request_json(base_url, "/persisted/456"), (202, {"restored": True}))
            self.assertEqual(request_json(base_url, "/persisted", {}), (201, {"created": True}))
            status, payload = request_json(
                base_url,
                "/_mockdock/openapi/import",
                {"routes": [imported_route("/persisted/{name}/")]},
            )
            self.assertEqual(status, 400)
            self.assertIn("路由已存在", payload["error"])

    def test_save_failure_rolls_back_routes_and_allows_retry(self):
        store_path = self.spec_path.with_suffix(".openapi-import.json")
        routes = [
            imported_route("/transient/{id}", {"saved": True}),
            imported_route("/transient", {"created": True}, method="POST", status=201),
        ]
        with running_server(self.spec_path) as base_url:
            store_path.mkdir()
            status, payload = request_json(base_url, "/_mockdock/openapi/import", {"routes": routes})
            self.assertEqual(status, 500)
            self.assertIn("无法保存导入路由", payload["error"])
            _, listed = request_json(base_url, "/_mockdock/routes")
            self.assertEqual(
                {(route["method"], route["path"]) for route in listed["routes"]},
                {("GET", "/health")},
            )
            self.assertEqual(request_json(base_url, "/transient/123")[0], 404)
            self.assertEqual(request_json(base_url, "/transient", {})[0], 404)
            self.assertEqual(list(self.spec_path.parent.glob("*.tmp")), [])
            store_path.rmdir()
            status, _ = request_json(base_url, "/_mockdock/openapi/import", {"routes": routes})
            self.assertEqual(status, 200)
            self.assertEqual(request_json(base_url, "/transient/123"), (200, {"saved": True}))
            self.assertEqual(request_json(base_url, "/transient", {}), (201, {"created": True}))


if __name__ == "__main__":
    unittest.main()
