"""端到端验证 Webhook 调试台向真实本地接收端发送并重发事件。"""

import json
import socket
import subprocess
import sys
import threading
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
            raise AssertionError(f"服务提前退出，退出码 {process.returncode}")
        try:
            status, body = request_json(url)
            if status == 200 and body.get("status") == "ok":
                return
        except (OSError, URLError, ValueError):
            time.sleep(0.05)
    raise AssertionError(f"服务未能及时启动：{url}")


class WebhookPlaygroundSmokeTest(unittest.TestCase):
    def test_send_replay_and_inspect_local_receiver_response(self):
        receiver_port = reserve_port()
        mock_port = reserve_port()
        receiver_url = f"http://127.0.0.1:{receiver_port}"
        mock_url = f"http://127.0.0.1:{mock_port}"
        receiver_output = []
        receiver = subprocess.Popen(
            [
                sys.executable,
                "-u",
                "examples/webhook_receiver.py",
                "--主机",
                "127.0.0.1",
                "--端口",
                str(receiver_port),
            ],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        def collect_receiver_output():
            for line in receiver.stdout:
                receiver_output.append(line)

        output_reader = threading.Thread(target=collect_receiver_output, daemon=True)
        output_reader.start()
        mock = None
        try:
            wait_ready(receiver, receiver_url + "/__mockdock/health")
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

            with urlopen(mock_url + "/", timeout=3) as response:
                self.assertEqual(response.status, 200)
                page = response.read().decode("utf-8")
            self.assertIn('id="playground-tab"', page)
            self.assertIn("Webhook 调试", page)
            self.assertIn('id="playground-page"', page)
            self.assertIn('id="playground-url"', page)
            self.assertIn('id="playground-event-name"', page)
            self.assertIn('id="playground-headers"', page)
            self.assertIn('id="playground-payload"', page)
            self.assertIn('id="send-playground-event"', page)
            self.assertIn('id="playground-events"', page)

            status, config = request_json(
                mock_url + "/_mockdock/webhook/playground/config",
                "POST",
                {"url": receiver_url + "/webhook"},
            )
            self.assertEqual(status, 200)
            self.assertEqual(config["url"], receiver_url + "/webhook")

            event_name = "order.created"
            headers = {"X-Playground-Test": "header-value"}
            payload = {
                "order_id": "订单-42",
                "amount": 18.5,
                "details": {"memo": "咖啡", "confirmed": True},
            }
            status, sent = request_json(
                mock_url + "/_mockdock/webhook/playground/events",
                "POST",
                {"event_name": event_name, "headers": headers, "payload": payload},
            )
            self.assertEqual(status, 200)
            self.assertEqual(sent["event_name"], event_name)
            self.assertEqual(sent["request"]["body"], payload)
            self.assertEqual(sent["status"], "success")
            self.assertEqual(sent["response_status"], 202)
            self.assertTrue(json.loads(sent["response_body"])["received"])

            event_id = sent["id"]
            status, records = request_json(
                mock_url + "/_mockdock/webhook/playground/events"
            )
            self.assertEqual(status, 200)
            self.assertEqual(records["events"][0]["id"], event_id)
            status, detail = request_json(
                mock_url + f"/_mockdock/webhook/playground/events/{event_id}"
            )
            self.assertEqual(status, 200)
            self.assertEqual(detail["response_status"], 202)
            self.assertEqual(detail["response_body"], sent["response_body"])

            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                output = "".join(receiver_output)
                if "header-value" in output and "订单-42" in output:
                    break
                time.sleep(0.05)
            self.assertIn("header-value", output)
            received_payloads = [
                json.JSONDecoder().raw_decode(block.lstrip())[0]
                for block in output.split("请求体：\n")[1:]
            ]
            self.assertEqual(received_payloads, [payload])

            status, replayed = request_json(
                mock_url + f"/_mockdock/webhook/playground/events/{event_id}/replay",
                "POST",
                {},
            )
            self.assertEqual(status, 200)
            self.assertEqual(replayed["id"], event_id)
            self.assertEqual(replayed["event_name"], event_name)
            self.assertEqual(replayed["request"]["body"], payload)
            self.assertEqual(replayed["response_status"], 202)
            self.assertEqual(len(replayed["attempts"]), 2)

            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                output = "".join(receiver_output)
                if output.count("收到 POST /webhook") >= 2:
                    break
                time.sleep(0.05)
            self.assertGreaterEqual(output.count("收到 POST /webhook"), 2)
            received_payloads = [
                json.JSONDecoder().raw_decode(block.lstrip())[0]
                for block in output.split("请求体：\n")[1:]
            ]
            self.assertEqual(received_payloads, [payload, payload])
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
                if process and process.stdout:
                    process.stdout.close()
            output_reader.join(timeout=1)


if __name__ == "__main__":
    unittest.main()
