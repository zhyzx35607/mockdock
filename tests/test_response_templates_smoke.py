"""HTTP smoke test for request-driven response templates."""

import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request, urlopen

from mockdock.server import create_server


ROOT = Path(__file__).resolve().parents[1]
SPEC = """\
openapi: 3.0.3
info:
  title: 响应模板测试
  version: 1.0.0
paths:
  /health:
    get:
      responses:
        '200':
          description: 服务可用
          content:
            application/json:
              example:
                ok: true
"""


def request(url, payload=None, method="POST"):
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data is not None else {}
    request = Request(url, data=data, method=method, headers=headers)
    with urlopen(request, timeout=2) as response:
        return response.status, response.headers.get_content_type(), response.read()


def request_json(url, payload=None, method="POST"):
    status, _, body = request(url, payload, method)
    return status, json.loads(body)


class ResponseTemplatesSmokeTest(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory(dir=ROOT)
        self.spec_path = Path(self.tempdir.name) / "openapi.yaml"
        self.spec_path.write_text(SPEC, encoding="utf-8")
        self.server = create_server(self.spec_path, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.tempdir.cleanup()

    def test_real_route_and_try_preview_render_request_variables(self):
        status, _ = request_json(
            self.base_url + "/_mockdock/routes",
            {"method": "POST", "path": "/users/{name}"},
        )
        self.assertEqual(status, 201)

        template = {
            "user": "{{path.name}}",
            "locale": "{{query.locale}}",
            "first_name": "{{json.profile.first_name}}",
        }
        status, _ = request_json(
            self.base_url + "/_mockdock/response-templates",
            {"route_id": "POST /users/{name}", "template": template},
            method="PUT",
        )
        self.assertEqual(status, 200)

        payload = {"profile": {"first_name": "艾达"}}
        status, actual = request_json(
            self.base_url + "/users/Ada?locale=zh-CN", payload
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            actual,
            {"user": "Ada", "locale": "zh-CN", "first_name": "艾达"},
        )

        status, missing = request_json(self.base_url + "/users/Ada")
        self.assertEqual(status, 200)
        self.assertEqual(
            missing,
            {
                "user": "Ada",
                "locale": "[missing request field: query.locale]",
                "first_name": "[missing request field: json.profile.first_name]",
            },
        )

        status, preview = request_json(
            self.base_url + "/_mockdock/try",
            {
                "method": "POST",
                "path": "/users/Grace?locale=ja-JP",
                "body": {"profile": {"first_name": "グレース"}},
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            preview["body"],
            {"user": "Grace", "locale": "ja-JP", "first_name": "グレース"},
        )

        text_template = "{{path.name}} / {{query.locale}} / {{json.profile.first_name}}"
        status, _ = request_json(
            self.base_url + "/_mockdock/response-templates",
            {
                "route_id": "POST /users/{name}",
                "template": text_template,
                "body_type": "text",
            },
            method="PUT",
        )
        self.assertEqual(status, 200)

        status, content_type, body = request(
            self.base_url + "/users/Grace?locale=ja-JP", payload
        )
        self.assertEqual(status, 200)
        self.assertEqual(content_type, "text/plain")
        self.assertEqual(body.decode("utf-8"), "Grace / ja-JP / 艾达")

        status, text_preview = request_json(
            self.base_url + "/_mockdock/try",
            {
                "method": "POST",
                "path": "/users/Ada?locale=zh-CN",
                "body": {"profile": {"first_name": "艾达"}},
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(text_preview["body_type"], "text")
        self.assertEqual(text_preview["body"], "Ada / zh-CN / 艾达")


if __name__ == "__main__":
    unittest.main()
