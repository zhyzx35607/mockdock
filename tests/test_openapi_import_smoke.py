"""OpenAPI 导入生成路由的精简冒烟检查。"""

import json
from pathlib import Path
import unittest

from mockdock.openapi_import import import_openapi


class OpenAPIImportSmokeTests(unittest.TestCase):
    def test_yaml_and_json_generate_editable_routes(self):
        example = Path(__file__).parents[1] / "examples" / "openapi.yaml"
        imported = import_openapi(example.read_text(encoding="utf-8"), example.name)
        routes = {(route["method"], route["path"]): route for route in imported["routes"]}

        listing = routes[("GET", "/api/books")]
        self.assertEqual(listing["response_example"][0]["title"], "百年孤独")
        self.assertEqual(
            next(item["value"] for item in listing["request_examples"]["parameters"] if item["name"] == "q"),
            "百年孤独",
        )
        create = routes[("POST", "/api/books")]
        self.assertEqual(create["status"], 201)
        self.assertEqual(create["request_example"]["title"], "新书")

        json_import = import_openapi(
            '{"openapi":"3.0.3","paths":{"/items/{itemId}":{"get":'
            '{"parameters":[{"name":"itemId","in":"path","required":true,"schema":{"type":"integer"}}],'
            '"responses":{"200":{"description":"ok","content":{"application/json":{"example":{"ok":true}}}}}}}}}'
        )
        detail = json_import["routes"][0]
        self.assertEqual(detail["response_example"], {"ok": True})
        self.assertEqual(detail["request_examples"]["parameters"][0]["value"], 1)
        self.assertTrue(detail["pattern"].match("/items/42"))

    def test_schema_without_examples_generates_nested_response_sample(self):
        spec = {
            "openapi": "3.0.3",
            "paths": {
                "/profiles": {
                    "get": {
                        "responses": {
                            "200": {
                                "description": "ok",
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "properties": {
                                                "id": {"type": "integer"},
                                                "profile": {
                                                    "type": "object",
                                                    "properties": {"name": {"type": "string"}},
                                                },
                                                "tags": {
                                                    "type": "array",
                                                    "items": {"type": "string"},
                                                },
                                            },
                                        }
                                    }
                                },
                            }
                        }
                    }
                }
            },
        }

        route = import_openapi(json.dumps(spec))["routes"][0]

        self.assertEqual(
            route["response_example"],
            {"id": 1, "profile": {"name": "示例值"}, "tags": ["示例值"]},
        )

    def test_local_path_item_reference_generates_route(self):
        spec = {
            "openapi": "3.1.0",
            "paths": {"/health": {"$ref": "#/components/pathItems/health"}},
            "components": {
                "pathItems": {
                    "health": {
                        "get": {
                            "summary": "健康检查",
                            "responses": {
                                "200": {
                                    "description": "ok",
                                    "content": {
                                        "application/json": {"example": {"ok": True}}
                                    },
                                }
                            },
                        }
                    }
                }
            },
        }

        route = import_openapi(json.dumps(spec))["routes"][0]

        self.assertEqual(
            (route["method"], route["path"], route["summary"]),
            ("GET", "/health", "健康检查"),
        )
        self.assertEqual(route["response_example"], {"ok": True})

    def test_openapi_31_response_schema_examples_with_nullable_type(self):
        spec = {
            "openapi": "3.1.0",
            "paths": {
                "/status": {
                    "get": {
                        "responses": {
                            "200": {
                                "description": "ok",
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "properties": {
                                                "state": {
                                                    "type": ["string", "null"],
                                                    "examples": ["ready"],
                                                }
                                            },
                                        }
                                    }
                                },
                            }
                        }
                    }
                }
            },
        }

        route = import_openapi(json.dumps(spec))["routes"][0]

        self.assertEqual(route["response_example"], {"state": "ready"})


if __name__ == "__main__":
    unittest.main()
