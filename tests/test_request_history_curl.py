"""Browser regression coverage for copying cURL from request history."""

import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.request import Request, urlopen

from mockdock.server import create_server


class RequestHistoryCurlCopyTest(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        spec_path = Path(self.tempdir.name) / "openapi.yaml"
        spec_path.write_text(
            """\
openapi: 3.0.3
info:
  title: Request cURL copy test
  version: 1.0.0
paths:
  /api/items:
    post:
      responses:
        '200':
          description: Item received
          content:
            application/json:
              example: {received: true}
""",
            encoding="utf-8",
        )
        self.server = create_server(spec_path, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.tempdir.cleanup()

    def test_redacts_sensitive_values_in_ampersand_separated_text_body(self):
        body = b"name=Ada with spaces, punctuation!/?&access_token=body-secret"
        request = Request(
            self.base_url + "/api/items",
            data=body,
            method="POST",
            headers={"Content-Type": "text/plain"},
        )
        with urlopen(request, timeout=5) as response:
            self.assertEqual(response.status, 200)
            response.read()

        with urlopen(self.base_url + "/_mockdock/request-log", timeout=5) as response:
            log = json.loads(response.read().decode("utf-8"))

        record = log["requests"][0]
        self.assertNotIn("body-secret", json.dumps(record))
        self.assertEqual(
            record["body"],
            "name=Ada with spaces, punctuation!/?&access_token=[已脱敏]",
        )

    def test_copies_method_path_headers_and_redacted_body(self):
        try:
            from playwright.sync_api import expect, sync_playwright
        except ImportError:
            self.skipTest("Browser regression requires Python Playwright and Chromium")

        body = {"item": {"sku": "sku-204", "quantity": 3}, "password": "body-secret"}
        request = Request(
            self.base_url + "/api/items?category=hardware&apiKey=query-secret",
            data=json.dumps(body).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": "Bearer header-secret",
                "Content-Type": "application/json",
                "X-Curl-Probe": "copied-header",
            },
        )
        with urlopen(request, timeout=5) as response:
            self.assertEqual(response.status, 200)
            response.read()

        with sync_playwright() as playwright:
            if not Path(playwright.chromium.executable_path).is_file():
                self.skipTest("Browser regression requires Playwright Chromium")

            browser = playwright.chromium.launch(headless=True)
            try:
                context = browser.new_context()
                context.grant_permissions(
                    ["clipboard-read", "clipboard-write"],
                    origin=self.base_url,
                )
                page = context.new_page()
                page.goto(self.base_url, wait_until="domcontentloaded")
                page.locator("#request-log-tab").click()
                record = page.locator("#request-log-list .request-record").filter(
                    has=page.locator(".method", has_text="POST")
                )
                expect(record).to_have_count(1)
                record.locator("summary").click()
                record.locator(".request-log-curl-copy").click()
                expect(record.locator(".request-log-curl-copy")).to_have_text("已复制")
                command = page.evaluate("() => navigator.clipboard.readText()")
            finally:
                browser.close()

        self.assertIn("curl -X 'POST'", command)
        self.assertIn(f"'{self.base_url}/api/items?", command)
        self.assertIn("category=hardware", command)
        self.assertIn("-H 'Content-Type: application/json'", command)
        self.assertIn("-H 'X-Curl-Probe: copied-header'", command)
        self.assertIn("--data-raw", command)
        self.assertIn('"sku":"sku-204"', command)
        for secret in ("query-secret", "header-secret", "body-secret"):
            with self.subTest(secret=secret):
                self.assertNotIn(secret, command)


if __name__ == "__main__":
    unittest.main()
