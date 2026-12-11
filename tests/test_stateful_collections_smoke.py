"""真实 Mock 服务中的临时集合 CRUD HTTP 烟测。"""

import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from mockdock.server import create_server


ROOT = Path(__file__).resolve().parents[1]
SPEC = """\
openapi: 3.0.3
info:
  title: 临时集合演示
  version: 1.0.0
paths:
  /api/books:
    get:
      responses:
        '200':
          description: 图书列表
    post:
      responses:
        '201':
          description: 新建图书
  /api/books/{book_id}:
    get:
      responses:
        '200':
          description: 图书详情
    put:
      responses:
        '200':
          description: 替换图书
    patch:
      responses:
        '200':
          description: 修改图书
    delete:
      responses:
        '200':
          description: 删除图书
"""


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


class StatefulCollectionsSmokeTest(unittest.TestCase):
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

    def test_create_read_patch_delete_and_reset_collection(self):
        status, collection = request_json(
            self.base_url + "/_mockdock/stateful-collections",
            "POST",
            {
                "name": "图书",
                "base_path": "/api/books",
                "id_field": "id",
                "records": [{"title": "初始图书", "author": "甲"}],
            },
        )
        self.assertEqual(status, 201)
        collection_id = collection["id"]
        initial_record = collection["records"][0]

        created_status, created = request_json(
            self.base_url + "/api/books",
            "POST",
            {"title": "新书", "author": "乙"},
        )
        self.assertEqual(created_status, 201)
        record_id = created["id"]
        self.assertEqual(
            request_json(self.base_url + "/api/books")[1],
            [initial_record, created],
        )
        self.assertEqual(
            request_json(self.base_url + f"/api/books/{record_id}")[1], created
        )

        patched_status, patched = request_json(
            self.base_url + f"/api/books/{record_id}",
            "PATCH",
            {"title": "已修改"},
        )
        self.assertEqual(patched_status, 200)
        self.assertEqual(patched["title"], "已修改")
        self.assertEqual(
            request_json(self.base_url + f"/api/books/{record_id}")[1], patched
        )

        deleted_status, _ = request_json(
            self.base_url + f"/api/books/{record_id}", "DELETE"
        )
        self.assertIn(deleted_status, {200, 204})
        missing_status, _ = request_json(
            self.base_url + f"/api/books/{record_id}"
        )
        self.assertEqual(missing_status, 404)

        _, records_view = request_json(
            self.base_url + f"/_mockdock/stateful-collections/{collection_id}/records"
        )
        self.assertEqual(records_view["records"], [initial_record])
        request_json(
            self.base_url + "/api/books",
            "POST",
            {"title": "演示后待重置", "author": "丙"},
        )
        reset_status, reset_result = request_json(
            self.base_url + f"/_mockdock/stateful-collections/{collection_id}/reset",
            "POST",
            {},
        )
        self.assertEqual(reset_status, 200)
        self.assertEqual(reset_result["records"], [initial_record])
        self.assertEqual(request_json(self.base_url + "/api/books")[1], [initial_record])


if __name__ == "__main__":
    unittest.main()
