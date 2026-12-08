import json
import threading
import unittest
from pathlib import Path
from urllib.request import Request, urlopen

from mockdock.server import create_server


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

            request = Request(
                base_url + "/api/books",
                data=json.dumps({"title": "新书", "author": "李四"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(request) as response:
                created = json.load(response)
                self.assertEqual(response.status, 201)
            self.assertEqual(created["id"], "book-003")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
