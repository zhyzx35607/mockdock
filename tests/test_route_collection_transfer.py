"""Real Mockdock HTTP tests for route collection transfer."""

import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from mockdock.server import create_server


SOURCE_SPEC = {
    "openapi": "3.0.3",
    "info": {"title": "Route transfer source", "version": "1.0.0"},
    "paths": {
        "/api/copied": {
            "get": {
                "summary": "Copied route",
                "responses": {
                    "200": {
                        "description": "Default response",
                        "content": {"application/json": {"example": {"origin": "source"}}},
                    }
                },
            }
        }
    },
}

TARGET_SPEC = {
    "openapi": "3.0.3",
    "info": {"title": "Route transfer target", "version": "1.0.0"},
    "paths": {
        "/api/target-only": {
            "get": {
                "responses": {
                    "200": {
                        "description": "Target response",
                        "content": {"application/json": {"example": {"origin": "target"}}},
                    }
                }
            }
        }
    },
}


def request_json(url, method="GET", payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    try:
        response = urlopen(request, timeout=3)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        return response.status, json.loads(raw) if raw else None


class RouteCollectionTransferTest(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.servers = []
        self.threads = []

    def tearDown(self):
        for server in self.servers:
            server.shutdown()
            server.server_close()
        for thread in self.threads:
            thread.join(timeout=3)
        self.tempdir.cleanup()

    def start_server(self, name, document):
        spec_path = Path(self.tempdir.name) / f"{name}.json"
        spec_path.write_text(json.dumps(document), encoding="utf-8")
        server = create_server(spec_path, port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.servers.append(server)
        self.threads.append(thread)
        return f"http://127.0.0.1:{server.server_port}"

    def test_exported_route_and_config_import_into_running_service(self):
        source_url = self.start_server("source", SOURCE_SPEC)
        target_url = self.start_server("target", TARGET_SPEC)
        route_id = "GET /api/copied"
        alternate_body = {"origin": "transferred configuration", "enabled": True}
        matched_body = {"origin": "request-matched configuration", "mode": "special"}

        created_status, created = request_json(
            source_url + "/_mockdock/response-variants",
            "POST",
            {
                "route_id": route_id,
                "variant": {
                    "id": "transferred",
                    "name": "Transferred response",
                    "status": 202,
                    "headers": {},
                    "body": alternate_body,
                },
            },
        )
        self.assertEqual(created_status, 201)
        self.assertEqual(created["variant"]["id"], "transferred")
        matched_status, matched = request_json(
            source_url + "/_mockdock/response-variants",
            "POST",
            {
                "route_id": route_id,
                "variant": {
                    "id": "request-matched",
                    "name": "Request matched response",
                    "status": 203,
                    "headers": {},
                    "body": matched_body,
                },
            },
        )
        self.assertEqual(matched_status, 201)
        self.assertEqual(matched["variant"]["id"], "request-matched")
        selected_status, _ = request_json(
            source_url + "/_mockdock/response-variants/selected",
            "PUT",
            {"route_id": route_id, "variant_id": "transferred"},
        )
        self.assertEqual(selected_status, 200)
        rules_status, rules = request_json(
            source_url + "/_mockdock/request-response-rules",
            "PUT",
            {
                "route_id": route_id,
                "default_response_id": "transferred",
                "rules": [
                    {
                        "id": "match-special-mode",
                        "name": "Special mode",
                        "enabled": True,
                        "response_variant_id": "request-matched",
                        "conditions": [
                            {
                                "source": "query",
                                "key": "mode",
                                "op": "equals",
                                "value": "special",
                            }
                        ],
                    }
                ],
            },
        )
        self.assertEqual(rules_status, 200)
        self.assertEqual(rules["rules"][0]["id"], "match-special-mode")
        self.assertEqual(
            request_json(source_url + "/api/copied"), (202, alternate_body)
        )
        self.assertEqual(
            request_json(source_url + "/api/copied?mode=special"),
            (203, matched_body),
        )

        export_status, bundle = request_json(
            source_url + "/_mockdock/route-collection/export"
        )
        self.assertEqual(export_status, 200)
        self.assertEqual(bundle["format"], "mockdock-route-collection")
        self.assertIsInstance(bundle["version"], int)
        self.assertEqual(len(bundle["routes"]), 1)
        exported_route = bundle["routes"][0]
        self.assertEqual(exported_route["route"]["method"], "GET")
        self.assertEqual(exported_route["route"]["path"], "/api/copied")
        self.assertIsInstance(exported_route["config"], dict)
        self.assertIn("transferred", json.dumps(exported_route["config"]))
        self.assertIn("match-special-mode", json.dumps(exported_route["config"]))
        self.assertIn("request-matched", json.dumps(exported_route["config"]))

        import_status, imported = request_json(
            target_url + "/_mockdock/route-collection/import", "POST", bundle
        )
        self.assertEqual(import_status, 200)
        self.assertEqual(imported["imported"], 1)
        self.assertIsInstance(imported["routes"], list)
        self.assertEqual(len(imported["routes"]), 2)
        self.assertIn("/api/copied", json.dumps(imported["routes"]))
        self.assertIn("/api/target-only", json.dumps(imported["routes"]))
        self.assertEqual(
            request_json(target_url + "/api/copied"), (202, alternate_body)
        )
        self.assertEqual(
            request_json(target_url + "/api/copied?mode=special"),
            (203, matched_body),
        )
        _, routes = request_json(target_url + "/_mockdock/routes")
        route_ids = [route["id"] for route in routes["routes"]]
        self.assertIn(route_id, route_ids)
        self.assertIn("GET /api/target-only", route_ids)

    def test_import_rejects_malformed_bundle_without_changing_routes(self):
        base_url = self.start_server("malformed", TARGET_SPEC)
        malformed_bundle = {
            "format": "not-a-mockdock-route-collection",
            "version": 1,
            "routes": [],
        }

        status, result = request_json(
            base_url + "/_mockdock/route-collection/import",
            "POST",
            malformed_bundle,
        )

        self.assertEqual(status, 400)
        self.assertIsInstance(result, dict)
        self.assertIn("error", result)
        _, routes = request_json(base_url + "/_mockdock/routes")
        self.assertEqual(
            [route["id"] for route in routes["routes"]],
            ["GET /api/target-only"],
        )
        self.assertEqual(
            request_json(base_url + "/api/target-only"), (200, {"origin": "target"})
        )


if __name__ == "__main__":
    unittest.main()
