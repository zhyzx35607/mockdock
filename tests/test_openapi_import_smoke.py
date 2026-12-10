"""OpenAPI 导入生成路由的精简冒烟检查。"""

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


if __name__ == "__main__":
    unittest.main()
