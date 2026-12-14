import json
import re
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlencode
from urllib.request import Request, urlopen

from mockdock.openapi import load_openapi

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "openapi.yaml"


def reserve_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def get_response(url, headers=None):
    request = Request(url, headers=headers or {})
    try:
        response = urlopen(request, timeout=2)
    except HTTPError as error:
        response = error
    with response:
        response_headers = {
            name.lower(): value for name, value in response.headers.items()
        }
        return response.status, response_headers, response.read()


class ScenarioSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        document = load_openapi(EXAMPLE)
        cls.request_path = None
        cls.scenario_map = None
        for path, path_item in document["paths"].items():
            operation = path_item.get("get", {})
            config = operation.get("x-mockdock-scenarios", {})
            scenario_map = config.get("scenarios", {})
            if len(scenario_map) >= 2:
                cls.request_path = re.sub(r"\{[^}/]+\}", "1", path)
                cls.scenario_map = scenario_map
                names = list(scenario_map)
                cls.scenario_names = names
                default = config.get("default")
                cls.global_scenario = next(
                    (name for name in names if name != default), names[1]
                )
                break
        if cls.scenario_map is None:
            raise RuntimeError("示例中至少需要一个配置了多个场景的 GET 接口")

        cls.defaultless_path = "/api/scenario-default"
        defaultless_operation = document["paths"][cls.defaultless_path]["get"]
        defaultless_config = defaultless_operation["x-mockdock-scenarios"]
        if "default" in defaultless_config:
            raise RuntimeError("默认场景覆盖接口不应声明 default")
        cls.defaultless_example = defaultless_operation["responses"]["200"]["content"][
            "application/json"
        ]["example"]
        cls.defaultless_named = defaultless_config["scenarios"]["named-only"]

        cls.port = reserve_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "mockdock",
                "--文档",
                str(EXAMPLE),
                "--主机",
                "127.0.0.1",
                "--端口",
                str(cls.port),
                "--场景",
                cls.global_scenario,
            ],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if cls.process.poll() is not None:
                stdout, stderr = cls.process.communicate()
                raise RuntimeError(
                    f"mockdock 启动失败，退出码 {cls.process.returncode}\n"
                    f"stdout: {stdout}\nstderr: {stderr}"
                )
            try:
                urlopen(f"{cls.base_url}/__mockdock/openapi", timeout=0.3).close()
                break
            except (OSError, URLError):
                time.sleep(0.05)
        else:
            cls.process.terminate()
            cls.process.wait(timeout=3)
            raise RuntimeError("mockdock 未能在 8 秒内启动")

    @classmethod
    def tearDownClass(cls):
        if cls.process.poll() is None:
            cls.process.terminate()
            try:
                cls.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                cls.process.kill()
                cls.process.wait(timeout=3)
        if cls.process.stdout:
            cls.process.stdout.close()
        if cls.process.stderr:
            cls.process.stderr.close()

    def test_named_scenarios_change_real_http_response(self):
        scenario_map = self.scenario_map
        request_path = self.request_path

        status, headers, body = get_response(f"{self.base_url}{request_path}")
        configured_global = scenario_map[self.global_scenario]
        self.assertEqual(status, configured_global["status"])
        self.assertEqual(json.loads(body), configured_global["body"])
        self.assertEqual(headers["x-mockdock-scenario-id"], self.global_scenario)
        self.assertEqual(
            unquote(headers["x-mockdock-scenario-name"]), self.global_scenario
        )

        responses = []

        for name in self.scenario_names:
            with self.subTest(scenario=name):
                status, headers, body = get_response(
                    f"{self.base_url}{request_path}?"
                    f"{urlencode({'__scenario': name})}"
                )
                configured = scenario_map[name]
                self.assertEqual(status, configured["status"])
                self.assertEqual(json.loads(body), configured["body"])
                self.assertEqual(headers["x-mockdock-scenario-id"], name)
                self.assertEqual(unquote(headers["x-mockdock-scenario-name"]), name)
                responses.append((status, body))

        self.assertNotEqual(responses[0], responses[1])

    def test_scenario_header_overrides_cli_default_and_query(self):
        selected_name = next(
            name
            for name, scenario in self.scenario_map.items()
            if name != self.global_scenario and scenario.get("headers")
        )
        status, headers, body = get_response(
            f"{self.base_url}{self.request_path}?"
            f"{urlencode({'__scenario': self.global_scenario})}",
            {"X-Mockdock-Scenario": selected_name},
        )

        configured = self.scenario_map[selected_name]
        self.assertEqual(status, configured["status"])
        self.assertEqual(json.loads(body), configured["body"])
        self.assertEqual(headers["x-mockdock-scenario-id"], selected_name)
        self.assertEqual(
            unquote(headers["x-mockdock-scenario-name"]), selected_name
        )
        for name, value in configured.get("headers", {}).items():
            self.assertEqual(headers[name.lower()], str(value))

    def test_missing_default_keeps_openapi_response_until_selected(self):
        status, _, body = get_response(f"{self.base_url}{self.defaultless_path}")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), self.defaultless_example)

        status, headers, body = get_response(
            f"{self.base_url}{self.defaultless_path}?"
            f"{urlencode({'__scenario': 'named-only'})}"
        )
        self.assertEqual(status, self.defaultless_named["status"])
        self.assertEqual(json.loads(body), self.defaultless_named["body"])
        self.assertEqual(headers["x-mockdock-scenario-id"], "named-only")
        self.assertEqual(unquote(headers["x-mockdock-scenario-name"]), "named-only")
        self.assertNotEqual(json.loads(body), self.defaultless_example)

    def test_web_entry_exposes_scenario_selection(self):
        status, _, body = get_response(self.base_url)
        page = body.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertIn("<select", page)
        self.assertIn("接口响应场景", page)
        self.assertIn("响应场景", page)
        self.assertIn("__scenario", page)
        self.assertRegex(page, r"\bfetch\(")

        status, _, body = get_response(f"{self.base_url}/__mockdock/openapi")
        self.assertEqual(status, 200)
        web_document = json.loads(body)
        self.assertEqual(
            web_document["x-mockdock-global-scenario"], self.global_scenario
        )
        operation = web_document["paths"][self.request_path]["get"]
        self.assertEqual(
            list(operation["x-mockdock-scenarios"]["scenarios"]),
            self.scenario_names,
        )


if __name__ == "__main__":
    unittest.main()
