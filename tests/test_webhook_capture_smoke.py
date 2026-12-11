"""真实服务冒烟验证：创建临时 Webhook、接收 curl 请求并生成 Mock 路由草稿。"""

import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from mockdock.webhook_capture import WebhookCaptureStore


ROOT = Path(__file__).resolve().parents[1]


def reserve_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def request_json(url, method="GET", body=None):
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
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


def wait_ready(process, url):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if process.poll() is not None:
            detail = process.stderr.read() if process.stderr else ""
            raise AssertionError(
                f"服务提前退出，退出码 {process.returncode}：{detail.strip()}"
            )
        try:
            status, body = request_json(url)
            if status == 200 and body.get("status") == "ok":
                return
        except (OSError, URLError, ValueError):
            time.sleep(0.05)
    raise AssertionError(f"服务未能及时启动：{url}")


class WebhookCaptureSmokeTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("curl"), "需要 curl 执行真实 Webhook 请求")
    def test_capture_curl_requests_and_create_route_draft(self):
        port = reserve_port()
        base_url = f"http://127.0.0.1:{port}"
        endpoint_token = None
        service_output = ""
        with tempfile.TemporaryDirectory(prefix=".tmp-webhook-capture-", dir=ROOT) as temp_dir:
            spec_path = Path(temp_dir) / "openapi.yaml"
            shutil.copyfile(ROOT / "examples" / "openapi.yaml", spec_path)
            service = subprocess.Popen(
                [
                    sys.executable,
                    "-u",
                    "-m",
                    "mockdock",
                    "--文档",
                    str(spec_path),
                    "--主机",
                    "127.0.0.1",
                    "--端口",
                    str(port),
                ],
                cwd=ROOT,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                wait_ready(service, base_url + "/__mockdock/health")
                with urlopen(base_url + "/", timeout=3) as response:
                    page = response.read().decode("utf-8")
                self.assertIn("临时 Webhook", page)

                status, created = request_json(
                    base_url + "/_mockdock/webhook/capture/endpoints", "POST", {"name": "订单回调"}
                )
                self.assertEqual(status, 201)
                endpoint = created["endpoint"]
                self.assertTrue(endpoint["id"])
                self.assertTrue(endpoint["token"])
                endpoint_token = endpoint["token"]
                callback_url = endpoint["url"]

                payload = {
                    "order_id": "订单-42",
                    "amount": 18.5,
                    "paid": True,
                    "api_token": "body-secret-sentinel",
                }
                sent = subprocess.run(
                    [
                        "curl",
                        "--silent",
                        "--show-error",
                        "--fail-with-body",
                        "-X",
                        "POST",
                        callback_url + "?source=shop&attempt=2&access_token=query-secret-sentinel",
                        "-H",
                        "Content-Type: application/json",
                        "-H",
                        "X-Shop-Signature: signature-secret-sentinel",
                        "-H",
                        "Authorization: Bearer header-secret-sentinel",
                        "--data-binary",
                        json.dumps(payload, ensure_ascii=False),
                        "-w",
                        "\\n%{http_code}",
                    ],
                    capture_output=True,
                    text=True,
                    check=True,
                    timeout=5,
                )
                self.assertTrue(sent.stdout.rstrip().endswith("202"), sent.stdout)

                get_response = subprocess.run(
                    ["curl", "--silent", "--show-error", "--fail-with-body", "-w", "\\n%{http_code}",
                     callback_url + "?source=health-check"],
                    capture_output=True,
                    text=True,
                    check=True,
                    timeout=5,
                )
                self.assertTrue(get_response.stdout.rstrip().endswith("202"), get_response.stdout)

                status, listed = request_json(
                    base_url + f"/_mockdock/webhook/capture/endpoints/{endpoint['id']}/requests"
                )
                self.assertEqual(status, 200)
                self.assertEqual(len(listed["requests"]), 2)
                self.assertEqual(listed["requests"][0]["method"], "GET")
                event = listed["requests"][1]
                self.assertEqual(event["method"], "POST")
                self.assertTrue(event["timestamp"])
                self.assertEqual(
                    event["query"],
                    {
                        "source": ["shop"],
                        "attempt": ["2"],
                        "access_token": ["[已脱敏]"],
                    },
                )
                safe_payload = {**payload, "api_token": "[已脱敏]"}
                self.assertEqual(event["body"], safe_payload)
                self.assertEqual(event["path"], "/__mockdock/webhook")
                self.assertNotIn(endpoint["token"], event["url"])
                self.assertEqual(event["headers"]["Content-Type"], "application/json")
                self.assertEqual(event["headers"]["X-Shop-Signature"], "[已脱敏]")
                self.assertEqual(event["headers"]["Authorization"], "[已脱敏]")

                status, detail = request_json(
                    base_url
                    + f"/_mockdock/webhook/capture/endpoints/{endpoint['id']}/requests/{event['id']}"
                )
                self.assertEqual(status, 200)
                self.assertEqual(
                    detail["request"]["raw_body"],
                    json.dumps(safe_payload, ensure_ascii=False),
                )

                status, drafted = request_json(
                    base_url
                    + f"/_mockdock/webhook/capture/endpoints/{endpoint['id']}/requests/{event['id']}/draft",
                    "POST",
                    {},
                )
                self.assertEqual(status, 200)
                draft = drafted["draft"]
                self.assertEqual(draft["method"], "POST")
                self.assertEqual(draft["path"], "/webhook")
                self.assertEqual(draft["query"], event["query"])
                self.assertEqual(draft["request_body"], safe_payload)
                self.assertEqual(draft["body_text"], json.dumps(safe_payload, ensure_ascii=False))

                exposed_data = json.dumps(
                    {"listed": listed, "detail": detail, "draft": drafted},
                    ensure_ascii=False,
                )
                self.assertNotIn("secret-sentinel", exposed_data)
                saved_capture = json.loads(
                    spec_path.with_suffix(".webhook-capture.json").read_text(encoding="utf-8")
                )
                persisted_requests = saved_capture["requests"][endpoint["id"]]
                self.assertNotIn("secret-sentinel", json.dumps(persisted_requests))
            finally:
                if service.poll() is None:
                    service.terminate()
                    try:
                        service.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        service.kill()
                        service.wait(timeout=3)
                if service.stderr:
                    service.stderr.close()
                if service.stdout:
                    service_output = service.stdout.read()
                    service.stdout.close()

        self.assertNotIn("secret-sentinel", service_output)
        self.assertIn("access_token=%5B%E5%B7%B2%E8%84%B1%E6%95%8F%5D", service_output)
        if endpoint_token is not None:
            self.assertNotIn(endpoint_token, service_output)

    def test_existing_capture_store_is_redacted_when_loaded(self):
        endpoint = {
            "id": "endpoint-id",
            "token": "callback-token",
            "path": "/__mockdock/webhook/callback-token",
            "url": "http://localhost/__mockdock/webhook/callback-token",
            "name": "legacy endpoint",
            "created_at": "2026-01-01T00:00:00Z",
        }
        raw_payload = '{"api_token": "body-secret-sentinel"}'
        legacy_event = {
            "id": "event-id",
            "timestamp": "2026-01-01T00:00:00Z",
            "method": "POST",
            "path": endpoint["path"],
            "url": endpoint["url"],
            "headers": {"Authorization": "header-secret-sentinel"},
            "query": {"access_token": ["query-secret-sentinel"]},
            "body": None,
            "raw_body": raw_payload,
            "content_type": "application/json",
        }
        with tempfile.TemporaryDirectory(prefix=".tmp-webhook-migration-", dir=ROOT) as temp_dir:
            store_path = Path(temp_dir) / "capture.json"
            store_path.write_text(
                json.dumps(
                    {
                        "endpoints": [endpoint],
                        "requests": {
                            endpoint["id"]: [legacy_event, "malformed-legacy-secret-sentinel"]
                        },
                    }
                ),
                encoding="utf-8",
            )

            store = WebhookCaptureStore(store_path)
            event = store.get_request(endpoint["id"], legacy_event["id"])
            listed = store.list_requests(endpoint["id"])
            draft = store.create_route_draft(endpoint["id"], legacy_event["id"])
            self.assertEqual(event["path"], "/__mockdock/webhook")
            self.assertNotIn(endpoint["token"], event["url"])
            self.assertEqual(event["headers"]["Authorization"], "[已脱敏]")
            self.assertEqual(event["query"]["access_token"], ["[已脱敏]"])
            self.assertEqual(event["raw_body"], '{"api_token": "[已脱敏]"}')
            self.assertEqual(listed, [event])
            self.assertEqual(draft["request_body"], event["raw_body"])
            saved_capture = json.loads(store_path.read_text(encoding="utf-8"))
            persisted_requests = saved_capture["requests"][endpoint["id"]]
            self.assertEqual(len(persisted_requests), 1)
            self.assertNotIn("secret-sentinel", json.dumps(persisted_requests))


if __name__ == "__main__":
    unittest.main()
