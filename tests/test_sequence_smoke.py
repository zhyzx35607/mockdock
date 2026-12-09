"""End-to-end check for importing and running the bundled API flow."""

import json
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "examples" / "openapi.yaml"
EXAMPLE = ROOT / "examples" / "scenario-sequence.json"


def reserve_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def read_json(url):
    with urlopen(url, timeout=2) as response:
        return json.load(response)


def post_json(url, payload):
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=5) as response:
        return json.load(response)


class SequenceSmokeTest(unittest.TestCase):
    def test_import_and_run_example_transfers_response_fields(self):
        sequence = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        port = reserve_port()
        base_url = f"http://127.0.0.1:{port}"
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "mockdock",
                "--文档",
                str(SPEC),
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
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    stdout, stderr = process.communicate()
                    self.fail(f"模拟服务启动失败\nstdout: {stdout}\nstderr: {stderr}")
                try:
                    read_json(base_url + "/__mockdock/health")
                    break
                except (OSError, URLError):
                    time.sleep(0.05)
            else:
                self.fail("模拟服务未能在 8 秒内启动")

            saved = post_json(base_url + "/_mockdock/sequences", sequence)["sequence"]
            available = read_json(base_url + "/_mockdock/sequences")["sequences"]
            self.assertIn(saved, available)

            results = post_json(
                base_url + "/_mockdock/run-sequence", {"steps": saved["steps"]}
            )["steps"]
            self.assertEqual(
                [item["step"]["id"] for item in results],
                [step["id"] for step in sequence["steps"]],
            )

            first = results[0]
            second = results[1]
            third = results[2]
            book_id = first["response"]["body"][0]["id"]
            self.assertEqual(second["request"]["path"], f"/api/books/{book_id}")
            self.assertEqual(first["response"]["status"], 200)
            detail = second["response"]["body"]
            self.assertEqual(detail["id"], book_id)
            self.assertEqual(
                third["request"]["body"],
                {"title": detail["title"], "author": detail["author"]},
            )
            self.assertEqual(third["response"]["status"], 201)
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=3)
            if process.stdout:
                process.stdout.close()
            if process.stderr:
                process.stderr.close()


if __name__ == "__main__":
    unittest.main()
