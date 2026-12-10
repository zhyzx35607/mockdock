import json
import threading
import unittest
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from mockdock.server import create_server


def logged_header(headers, name):
    return next(value for key, value in headers.items() if key.lower() == name.lower())


class MockServerSmokeTest(unittest.TestCase):
    def test_routes_web_page_and_mock_responses(self):
        spec = Path(__file__).parents[1] / "examples" / "openapi.yaml"
        server = create_server(spec)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base_url = f"http://127.0.0.1:{server.server_port}"

        try:
            with urlopen(base_url + "/") as response:
                page = response.read().decode("utf-8")
            self.assertIn("Mockdock", page)

            with urlopen(base_url + "/_mockdock/routes") as response:
                routes = json.load(response)["routes"]
            self.assertTrue(any(route["method"] == "GET" and route["path"] == "/api/books" for route in routes))

            with urlopen(base_url + "/api/books") as response:
                books = json.load(response)
            self.assertEqual(books[0]["title"], "百年孤独")

            with urlopen(base_url + "/api/books/book-001") as response:
                book = json.load(response)
            self.assertEqual(book, {"id": "book-001", "title": "百年孤独", "author": "加西亚·马尔克斯"})

            get_request = Request(
                base_url
                + "/api/books?"
                + urlencode({"q": "银河", "page": 2, "access_token": "query-secret-sentinel"}),
                headers={"X-Smoke": "get-value", "X-API-Key": "header-secret-sentinel"},
            )
            with urlopen(get_request) as response:
                self.assertEqual(response.status, 200)

            request = Request(
                base_url + "/api/books",
                data=json.dumps(
                    {"title": "新书", "author": "李四", "api_token": "body-secret-sentinel"}
                ).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "X-Smoke": "post-value",
                    "Authorization": "Bearer header-secret-sentinel",
                },
                method="POST",
            )
            with urlopen(request) as response:
                created = json.load(response)
                self.assertEqual(response.status, 201)
            self.assertEqual(created["id"], "book-003")

            with urlopen(base_url + "/_mockdock/request-log") as response:
                request_rows = json.load(response)["requests"]
            logged_get = next(row for row in request_rows if row["method"] == "GET" and "q" in row["query"])
            logged_post = next(row for row in request_rows if row["method"] == "POST")
            self.assertEqual(
                logged_get["query"],
                {"q": ["银河"], "page": ["2"], "access_token": "[已脱敏]"},
            )
            self.assertEqual(logged_get["headers"]["X-Smoke"], "get-value")
            self.assertEqual(logged_header(logged_get["headers"], "X-API-Key"), "[已脱敏]")
            self.assertEqual(
                logged_post["body"],
                {"title": "新书", "author": "李四", "api_token": "[已脱敏]"},
            )
            self.assertEqual(logged_post["headers"]["X-Smoke"], "post-value")
            self.assertEqual(
                logged_header(logged_post["headers"], "Authorization"), "[已脱敏]"
            )
            self.assertNotIn(
                "secret-sentinel", json.dumps(request_rows, ensure_ascii=False)
            )

            with urlopen(base_url + "/") as response:
                self.assertIn("请求日志", response.read().decode("utf-8"))

            clear = Request(base_url + "/_mockdock/request-log", method="DELETE")
            with urlopen(clear) as response:
                self.assertEqual(json.load(response), {"cleared": True})
            with urlopen(base_url + "/_mockdock/request-log") as response:
                self.assertEqual(json.load(response), {"requests": []})
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
