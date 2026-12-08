import json
import re
import subprocess
import sys
import unittest
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from mockdock.openapi import load_openapi
from mockdock.request_examples import generate_request_example


ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "examples" / "openapi.yaml"


class RequestExamplesSmokeTest(unittest.TestCase):
    def test_numeric_samples_respect_openapi_exclusive_bounds(self):
        document = {}
        operation = {
            "parameters": [
                {
                    "name": "count",
                    "in": "query",
                    "schema": {
                        "type": "integer",
                        "minimum": 2,
                        "exclusiveMinimum": True,
                        "maximum": 4,
                        "exclusiveMaximum": True,
                    },
                },
                {
                    "name": "score",
                    "in": "query",
                    "schema": {
                        "type": "number",
                        "exclusiveMinimum": 5,
                        "exclusiveMaximum": 6,
                    },
                },
            ]
        }

        examples = generate_request_example(document, "/items", operation)["parameters"]
        values = {parameter["name"]: parameter["value"] for parameter in examples}
        self.assertEqual(values["count"], 3)
        self.assertGreater(values["score"], 5)
        self.assertLess(values["score"], 6)

    def test_generated_values_match_spec_and_run_through_cli_server(self):
        document = load_openapi(SPEC)
        process = subprocess.Popen(
            [
                sys.executable,
                "-u",
                "-m",
                "mockdock",
                "--文档",
                str(SPEC),
                "--主机",
                "127.0.0.1",
                "--端口",
                "0",
            ],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        try:
            startup = process.stdout.readline()
            match = re.fullmatch(r"Mockdock 已启动：http://127\.0\.0\.1:(\d+)/\n", startup)
            self.assertIsNotNone(match, f"服务未通过 CLI 启动：{startup!r}")
            base_url = f"http://127.0.0.1:{match.group(1)}"

            with urlopen(base_url + "/") as response:
                page = response.read().decode("utf-8")
            self.assertIn("填入请求示例", page)
            self.assertIn("发送请求", page)

            with urlopen(base_url + "/_mockdock/routes") as response:
                routes = json.load(response)["routes"]
            examples = {
                (route["method"], route["path"]): route["request_examples"]
                for route in routes
            }

            books_path = "/api/books"
            books_get = document["paths"][books_path]["get"]
            list_example = examples[("GET", books_path)]
            list_parameters = {
                item["name"]: item["value"]
                for item in list_example["parameters"]
            }
            for parameter in books_get["parameters"]:
                expected = parameter.get("example", parameter.get("schema", {}).get("default"))
                self.assertEqual(list_parameters[parameter["name"]], expected)
            self.assertEqual(list_parameters["q"], "百年孤独")

            query = urlencode(
                {
                    item["name"]: list_parameters[item["name"]]
                    for item in books_get["parameters"]
                    if item["in"] == "query"
                }
            )
            list_request = Request(
                f"{base_url}{books_path}?{query}",
                headers={
                    item["name"]: str(list_parameters[item["name"]])
                    for item in books_get["parameters"]
                    if item["in"] == "header"
                }
                | {
                    "Cookie": "; ".join(
                        f"{item['name']}={list_parameters[item['name']]}"
                        for item in books_get["parameters"]
                        if item["in"] == "cookie"
                    )
                },
            )
            with urlopen(list_request) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(json.load(response)[0]["title"], "百年孤独")

            detail_path = "/api/books/{bookId}"
            detail_example = examples[("GET", detail_path)]
            detail_parameters = {
                item["name"]: item["value"]
                for item in detail_example["parameters"]
            }
            detail_operation = document["paths"][detail_path]["get"]
            for parameter in detail_operation["parameters"]:
                expected = parameter.get("example", parameter.get("schema", {}).get("default"))
                self.assertEqual(detail_parameters[parameter["name"]], expected)
            request_path = detail_path.replace(
                "{bookId}", quote(str(detail_parameters["bookId"]), safe="")
            )
            detail_query = urlencode(
                {"includeReviews": detail_parameters["includeReviews"]}
            )
            with urlopen(f"{base_url}{request_path}?{detail_query}") as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(json.load(response)["id"], "book-001")

            create_path = "/api/books"
            create_example = examples[("POST", create_path)]
            request_body = document["paths"][create_path]["post"]["requestBody"]
            expected_body = request_body["content"]["application/json"]["example"]
            self.assertEqual(create_example["body"], expected_body)
            request = Request(
                base_url + create_path,
                data=json.dumps(create_example["body"], ensure_ascii=False).encode("utf-8"),
                headers={"Content-Type": create_example["body_media_type"]},
                method="POST",
            )
            with urlopen(request) as response:
                created = json.load(response)
                self.assertEqual(response.status, 201)
            self.assertEqual(created["title"], expected_body["title"])
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=5)
            process.stdout.close()
            process.stderr.close()


if __name__ == "__main__":
    unittest.main()
