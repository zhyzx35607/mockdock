"""端到端验证真实模拟服务、Webhook 接收示例和失败重放。"""

import json
import socket
import subprocess
import sys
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
    data = None if body is None else json.dumps(body).encode("utf-8")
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


def request_text(url):
    with urlopen(url, timeout=3) as response:
        return response.status, response.read().decode("utf-8")


def wait_ready(process, url):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise AssertionError(f"服务提前退出，退出码 {process.returncode}")
        try:
            status, body = request_json(url)
            if status == 200 and body.get("status") == "ok":
                return
        except (OSError, URLError, ValueError):
            time.sleep(0.05)
    raise AssertionError(f"服务未能及时启动：{url}")


class WebhookSmokeTest(unittest.TestCase):
    def test_configure_capture_and_replay_failed_callback(self):
        receiver_port = reserve_port()
        mock_port = reserve_port()
        receiver_url = f"http://127.0.0.1:{receiver_port}"
        mock_url = f"http://127.0.0.1:{mock_port}"
        receiver = subprocess.Popen(
            [
                sys.executable,
                "examples/webhook_receiver.py",
                "--主机",
                "127.0.0.1",
                "--端口",
                str(receiver_port),
            ],
            cwd=ROOT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        mock = None
        try:
            wait_ready(receiver, receiver_url + "/__mockdock/health")
            status, _ = request_json(receiver_url + "/wrong-path", "POST", {})
            self.assertEqual(status, 404)
            mock = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "mockdock",
                    "--文档",
                    str(ROOT / "examples" / "openapi.yaml"),
                    "--主机",
                    "127.0.0.1",
                    "--端口",
                    str(mock_port),
                ],
                cwd=ROOT,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
            )
            wait_ready(mock, mock_url + "/__mockdock/health")
            page_status, page = request_text(mock_url + "/")
            self.assertEqual(page_status, 200)
            self.assertIn("Webhook", page)
            self.assertIn("重放", page)
            self.assertIn("复制", page)

            status, error = request_json(
                mock_url + "/_mockdock/webhook/config", "POST", {"url": "file:///tmp/events"}
            )
            self.assertEqual(status, 400)
            self.assertIn("HTTP", error["error"])
            status, error = request_json(
                mock_url + "/_mockdock/webhook/config", "POST", {"url": 123}
            )
            self.assertEqual(status, 400)

            status, config = request_json(
                mock_url + "/_mockdock/webhook/config",
                "POST",
                {"url": receiver_url + "/webhook"},
            )
            self.assertEqual(status, 200)
            self.assertEqual(config["url"], receiver_url + "/webhook")

            status, _ = request_json(receiver_url + "/__control/fail-next", "POST", {})
            self.assertEqual(status, 200)
            sent_body = {"title": "Webhook 冒烟测试", "author": "测试用户"}
            status, response = request_json(
                mock_url + "/api/books", "POST", sent_body
            )
            self.assertEqual(status, 201)
            self.assertEqual(response["title"], "新书")

            status, event_list = request_json(mock_url + "/_mockdock/webhook/events")
            self.assertEqual(status, 200)
            event = event_list["events"][0]
            event_id = event["id"]
            self.assertTrue(event["sent_at"])
            self.assertEqual(event["request"]["method"], "POST")
            self.assertEqual(event["request"]["path"], "/api/books")
            self.assertEqual(event["request"]["body"], sent_body)
            self.assertEqual(
                event["request"]["headers"]["Content-Type"], "application/json"
            )
            self.assertEqual(event["response"]["status"], 201)
            self.assertEqual(event["status"], "failed")
            self.assertEqual(event["response_status"], 503)
            self.assertEqual(len(event["attempts"]), 1)

            status, detail = request_json(
                mock_url + f"/_mockdock/webhook/events/{event_id}"
            )
            self.assertEqual(status, 200)
            self.assertEqual(detail["callback_payload"]["request"]["body"], sent_body)

            status, replay = request_json(
                mock_url + f"/_mockdock/webhook/events/{event_id}/replay", "POST", {}
            )
            self.assertEqual(status, 200)
            self.assertEqual(replay["status"], "success")
            self.assertEqual(replay["response_status"], 202)
            self.assertEqual(len(replay["attempts"]), 2)
            self.assertIn("received", replay["response_body"])
        finally:
            for process in (mock, receiver):
                if process and process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=3)
                if process and process.stderr:
                    process.stderr.close()


if __name__ == "__main__":
    unittest.main()
