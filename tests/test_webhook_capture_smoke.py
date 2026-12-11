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
        with tempfile.TemporaryDirectory(prefix=".tmp-webhook-capture-", dir=ROOT) as temp_dir:
            spec_path = Path(temp_dir) / "openapi.yaml"
            shutil.copyfile(ROOT / "examples" / "openapi.yaml", spec_path)
            service = subprocess.Popen(
                [
                    sys.executable,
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
                stdout=subprocess.DEVNULL,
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
                callback_url = endpoint["url"]

                payload = {"order_id": "订单-42", "amount": 18.5, "paid": True}
                sent = subprocess.run(
                    [
                        "curl",
                        "--silent",
                        "--show-error",
                        "--fail-with-body",
                        "-X",
                        "POST",
                        callback_url + "?source=shop&attempt=2",
                        "-H",
                        "Content-Type: application/json",
                        "-H",
                        "X-Shop-Signature: smoke-test",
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
                self.assertEqual(event["query"], {"source": ["shop"], "attempt": ["2"]})
                self.assertEqual(event["body"], payload)
                self.assertEqual(event["headers"]["Content-Type"], "application/json")
                self.assertEqual(event["headers"]["X-Shop-Signature"], "smoke-test")

                status, detail = request_json(
                    base_url
                    + f"/_mockdock/webhook/capture/endpoints/{endpoint['id']}/requests/{event['id']}"
                )
                self.assertEqual(status, 200)
                self.assertEqual(detail["request"]["raw_body"], json.dumps(payload, ensure_ascii=False))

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
                self.assertEqual(draft["request_body"], payload)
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


if __name__ == "__main__":
    unittest.main()
