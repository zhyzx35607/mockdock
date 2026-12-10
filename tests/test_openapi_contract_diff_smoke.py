import copy
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request, urlopen

import yaml

from mockdock.server import create_server


class OpenAPIContractDiffSmokeTest(unittest.TestCase):
    def test_imports_two_local_specs_and_returns_browsable_changes(self):
        root = Path(__file__).resolve().parents[1]
        before_path = root / "examples" / "openapi.yaml"
        before_text = before_path.read_text(encoding="utf-8")
        after_document = copy.deepcopy(yaml.safe_load(before_text))
        paths = after_document["paths"]
        paths["/api/books"]["get"]["parameters"][0]["example"] = "小王子"
        paths["/api/books"]["post"]["requestBody"]["required"] = False
        paths["/api/books"]["get"]["responses"]["200"]["description"] = "更新后的图书列表"
        paths.pop("/api/profile")
        paths["/api/books/export"] = {
            "get": {
                "summary": "导出图书",
                "responses": {"200": {"description": "导出的图书"}},
            }
        }

        with tempfile.TemporaryDirectory() as directory:
            after_path = Path(directory) / "openapi-v2.json"
            after_path.write_text(json.dumps(after_document, ensure_ascii=False), encoding="utf-8")
            server = create_server(before_path, port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base_url = f"http://127.0.0.1:{server.server_port}"

            try:
                with urlopen(base_url + "/") as response:
                    page = response.read().decode("utf-8")
                self.assertIn('id="comparison-tab"', page)
                self.assertIn("下载当前差异报告", page)
                self.assertIn("查看接口", page)

                request = Request(
                    base_url + "/_mockdock/openapi-diff",
                    data=json.dumps(
                        {"before": before_text, "after": after_path.read_text(encoding="utf-8")},
                        ensure_ascii=False,
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(request) as response:
                    result = json.load(response)

                changes = result["changes"]
                identified = {
                    (change["method"], change["path"], change["kind"], change["status"])
                    for change in changes
                }
                self.assertTrue(
                    {
                        ("GET", "/api/books", "parameter", "changed"),
                        ("POST", "/api/books", "request_body", "changed"),
                        ("GET", "/api/books", "response", "changed"),
                        ("GET", "/api/profile", "operation", "removed"),
                        ("GET", "/api/books/export", "operation", "added"),
                    }.issubset(identified)
                )
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
