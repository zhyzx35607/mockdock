"""End-to-end check for importing, saving, and running the bundled API flow."""

import json
import shutil
import socket
import subprocess
import sys
import tempfile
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


def start_server(spec_path):
    port = reserve_port()
    process = subprocess.Popen(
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
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    base_url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if process.poll() is not None:
            output, _ = process.communicate()
            raise AssertionError(f"模拟服务启动失败\n{output}")
        try:
            read_json(base_url + "/__mockdock/health")
            return process, base_url
        except (OSError, URLError):
            time.sleep(0.05)
    stop_server(process)
    raise AssertionError("模拟服务未能在 8 秒内启动")


def stop_server(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate(timeout=3)
    elif process.stdout:
        process.stdout.close()


class SequenceSmokeTest(unittest.TestCase):
    def test_saved_example_reloads_and_transfers_response_fields(self):
        sequence = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        processes = []

        with tempfile.TemporaryDirectory() as temporary_directory:
            spec_path = Path(temporary_directory) / "openapi.yaml"
            shutil.copyfile(SPEC, spec_path)
            sequence_store = spec_path.with_suffix(".scenario-sequences.json")

            try:
                process, base_url = start_server(spec_path)
                processes.append(process)
                saved = post_json(base_url + "/_mockdock/sequences", sequence)["sequence"]
                self.assertTrue(sequence_store.is_file())
                stop_server(process)

                process, base_url = start_server(spec_path)
                processes.append(process)
                available = read_json(base_url + "/_mockdock/sequences")["sequences"]
                self.assertIn(saved, available)

                with urlopen(base_url + "/", timeout=2) as response:
                    page = response.read().decode("utf-8")
                self.assertIn("多步骤接口流程", page)
                self.assertIn("运行流程", page)
                self.assertIn("实际请求", page)

                results = post_json(
                    base_url + "/_mockdock/run-sequence", {"steps": saved["steps"]}
                )["steps"]

                self.assertEqual(
                    [item["step"]["id"] for item in results],
                    [step["id"] for step in sequence["steps"]],
                )
                self.assertEqual(
                    [item["request"]["method"] for item in results],
                    ["GET", "GET", "POST"],
                )

                first, second, third = results
                book_id = first["response"]["body"][0]["id"]
                self.assertEqual(first["request"]["path"], "/api/books")
                self.assertEqual(first["response"]["status"], 200)
                self.assertEqual(second["request"]["path"], f"/api/books/{book_id}")
                self.assertEqual(second["response"]["body"]["id"], book_id)
                self.assertEqual(
                    third["request"]["body"],
                    {
                        "title": second["response"]["body"]["title"],
                        "author": second["response"]["body"]["author"],
                    },
                )
                self.assertEqual(third["response"]["status"], 201)
                self.assertEqual(third["response"]["body"]["id"], "book-003")
            finally:
                for process in processes:
                    stop_server(process)


if __name__ == "__main__":
    unittest.main()
