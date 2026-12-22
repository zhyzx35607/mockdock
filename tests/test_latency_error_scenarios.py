"""Real HTTP smoke test for editable latency and error responses."""

import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import unquote, urlencode
from urllib.request import Request, urlopen

from mockdock.server import create_server


ROOT = Path(__file__).resolve().parents[1]
SPEC = """\
openapi: 3.0.3
info:
  title: 场景测试
  version: 1.0.0
paths:
  /health:
    get:
      responses:
        '200':
          description: 正常响应
          content:
            application/json:
              example: {ok: true}
"""


def _parse_cpu_list(value):
    cpus = set()
    for item in value.strip().split(","):
        if not item:
            continue
        bounds = item.split("-", 1)
        start = int(bounds[0])
        end = int(bounds[-1])
        cpus.update(range(start, end + 1))
    return cpus


def _online_cpus():
    try:
        online = Path("/sys/devices/system/cpu/online").read_text(encoding="ascii")
        cpus = _parse_cpu_list(online)
    except (OSError, ValueError):
        cpus = set(range(os.cpu_count() or 1))
    return sorted(cpus)


def _cpu_times():
    times = {}
    try:
        with Path("/proc/stat").open(encoding="ascii") as stat_file:
            for line in stat_file:
                fields = line.split()
                if len(fields) < 5 or not fields[0].startswith("cpu"):
                    continue
                try:
                    cpu = int(fields[0][3:])
                    values = [int(value) for value in fields[1:]]
                except (ValueError, IndexError):
                    continue
                idle = values[3] + (values[4] if len(values) > 4 else 0)
                total = sum(values)
                times[cpu] = (total, idle)
    except OSError:
        return {}
    return times


def _least_busy_cpu(cpus):
    before = _cpu_times()
    if not before:
        return None
    time.sleep(0.05)
    after = _cpu_times()
    loads = {}
    for cpu in cpus:
        first = before.get(cpu)
        second = after.get(cpu)
        if first is None or second is None:
            continue
        total_delta = second[0] - first[0]
        idle_delta = second[1] - first[1]
        if total_delta > 0:
            loads[cpu] = 1 - (idle_delta / total_delta)
    return min(loads, key=loads.get) if loads else None


def _isolate_test_cpu():
    if not hasattr(os, "sched_getaffinity") or not hasattr(os, "sched_setaffinity"):
        return None
    try:
        original = os.sched_getaffinity(0)
    except OSError:
        return None
    candidates = _online_cpus()
    if not candidates:
        return original
    preferred = [cpu for cpu in candidates if cpu not in original]
    preferred.extend(cpu for cpu in candidates if cpu in original)
    target = _least_busy_cpu(preferred) or preferred[0]
    for cpu in [target, *preferred]:
        try:
            os.sched_setaffinity(0, {cpu})
            return original
        except OSError:
            continue
    return original


def _restore_test_cpu(original):
    if original is None or not hasattr(os, "sched_setaffinity"):
        return
    try:
        os.sched_setaffinity(0, original)
    except OSError:
        pass


def request(url, method="GET", payload=None, timeout=3):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    try:
        response = urlopen(req, timeout=timeout)
    except HTTPError as error:
        response = error
    with response:
        return response.status, response.headers, response.read()


class LatencyErrorScenarioSmokeTest(unittest.TestCase):
    def setUp(self):
        self.original_affinity = _isolate_test_cpu()
        self.tempdir = tempfile.TemporaryDirectory(dir=ROOT)
        self.spec_path = Path(self.tempdir.name) / "openapi.yaml"
        self.spec_path.write_text(SPEC, encoding="utf-8")
        self.server = create_server(self.spec_path, port=0)
        self.original_handle_error = self.server.handle_error
        self.ignore_expected_disconnect = False

        def handle_error(request_socket, client_address):
            error = sys.exc_info()[1]
            if self.ignore_expected_disconnect and isinstance(error, BrokenPipeError):
                return
            self.original_handle_error(request_socket, client_address)

        self.server.handle_error = handle_error
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.handle_error = self.original_handle_error
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.tempdir.cleanup()
        _restore_test_cpu(self.original_affinity)

    def manage(self, method, payload=None, selected=False):
        path = "/_mockdock/response-variants"
        if selected:
            path += "/selected"
        return request(self.base_url + path, method, payload)

    def route_delays(self, method="GET", payload=None):
        return request(self.base_url + "/_mockdock/route-delays", method, payload)

    def restart_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.server = create_server(self.spec_path, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def test_route_delay_api_contract_and_persistence(self):
        status, _, body = self.route_delays()
        self.assertEqual(status, 200, body)
        saved_route = next(
            route for route in json.loads(body)["routes"] if route["id"] == "GET /health"
        )
        self.assertFalse(saved_route["configured"])
        self.assertEqual(saved_route["latency_ms"], 0)

        status, _, body = self.route_delays(
            "POST", {"route_id": "GET /health", "latency_ms": 120000}
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)["latency_ms"], 120000)

        for latency_ms in (-1, 120001, 1.5, True):
            with self.subTest(latency_ms=latency_ms):
                status, _, body = self.route_delays(
                    "POST", {"route_id": "GET /health", "latency_ms": latency_ms}
                )
                self.assertEqual(status, 400, body)

        status, _, body = self.route_delays(
            "POST", {"route_id": "GET /missing", "latency_ms": 1}
        )
        self.assertEqual(status, 404, body)

        status, _, body = self.route_delays()
        saved_route = next(
            route for route in json.loads(body)["routes"] if route["id"] == "GET /health"
        )
        self.assertTrue(saved_route["configured"])
        self.assertEqual(saved_route["latency_ms"], 120000)

        self.restart_server()
        status, _, body = self.route_delays()
        saved_route = next(
            route for route in json.loads(body)["routes"] if route["id"] == "GET /health"
        )
        self.assertTrue(saved_route["configured"])
        self.assertEqual(saved_route["latency_ms"], 120000)

        status, _, body = self.route_delays("DELETE", {"route_id": "GET /health"})
        self.assertEqual(status, 200, body)
        self.assertTrue(json.loads(body)["deleted"])
        status, _, body = self.route_delays()
        saved_route = next(
            route for route in json.loads(body)["routes"] if route["id"] == "GET /health"
        )
        self.assertFalse(saved_route["configured"])
        self.assertEqual(saved_route["latency_ms"], 0)

    def test_route_delay_applies_to_selected_response_before_sending(self):
        status, _, body = self.route_delays(
            "POST", {"route_id": "GET /health", "latency_ms": 100}
        )
        self.assertEqual(status, 200, body)
        variant = {
            "id": "route-delay-variant",
            "name": "路由延迟场景",
            "status": 200,
            "body": {"ok": True, "mode": "route-delay"},
            "latency_ms": 80,
            "enabled": True,
        }
        status, _, body = self.manage(
            "POST", {"route_id": "GET /health", "variant": variant}
        )
        self.assertEqual(status, 201, body)
        started = time.monotonic()
        status, headers, body = request(
            self.base_url
            + "/health?"
            + urlencode({"__scenario": "route-delay-variant"})
        )
        elapsed_ms = (time.monotonic() - started) * 1000
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), variant["body"])
        self.assertGreaterEqual(elapsed_ms, 150)
        self.assertGreaterEqual(int(headers["X-Mockdock-Response-Time-Ms"]), 150)

        trial_started = time.monotonic()
        status, _, body = request(
            self.base_url + "/_mockdock/try",
            "POST",
            {"method": "GET", "path": "/health", "scenario": variant["id"]},
        )
        trial_elapsed_ms = (time.monotonic() - trial_started) * 1000
        self.assertEqual(status, 200, body)
        trial = json.loads(body)
        self.assertEqual(trial["body"], variant["body"])
        self.assertEqual(trial["latency_ms"], variant["latency_ms"])
        self.assertGreaterEqual(trial["elapsed_ms"], 160)
        self.assertGreaterEqual(trial_elapsed_ms, 160)
        self.assertLessEqual(trial_elapsed_ms, 500)

    def test_latency_management_api_accepts_limits_and_rejects_invalid_values(self):
        route_id = "GET /health"
        valid_variants = [
            {
                "id": "minimum-latency",
                "name": "最小延迟",
                "status": 200,
                "latency_ms": 0,
                "enabled": True,
            },
            {
                "id": "maximum-latency",
                "name": "最大延迟",
                "status": 200,
                "latency_ms": 120000,
                "enabled": True,
            },
            {
                "id": "full-random-range",
                "name": "完整随机范围",
                "status": 200,
                "latency_mode": "random",
                "latency_min_ms": 0,
                "latency_max_ms": 120000,
                "enabled": True,
            },
        ]
        for variant in valid_variants:
            with self.subTest(variant=variant["id"]):
                status, _, body = self.manage(
                    "POST", {"route_id": route_id, "variant": variant}
                )
                self.assertEqual(status, 201, body)
                saved = json.loads(body)["variant"]
                self.assertEqual(saved["latency_mode"], variant.get("latency_mode", "fixed"))
                self.assertEqual(saved["latency_ms"], variant.get("latency_ms", 0))
                self.assertEqual(saved["latency_min_ms"], variant.get("latency_min_ms", 0))
                self.assertEqual(saved["latency_max_ms"], variant.get("latency_max_ms", 0))

        invalid_latency = [
            ("negative-fixed", {"latency_ms": -1}),
            ("too-large-fixed", {"latency_ms": 120001}),
            ("fractional-fixed", {"latency_ms": 1.5}),
            ("boolean-fixed", {"latency_ms": True}),
            ("unknown-mode", {"latency_mode": "normal"}),
            ("negative-random-min", {"latency_mode": "random", "latency_min_ms": -1}),
            ("too-large-random-max", {"latency_mode": "random", "latency_max_ms": 120001}),
            (
                "reversed-random-range",
                {"latency_mode": "random", "latency_min_ms": 2, "latency_max_ms": 1},
            ),
        ]
        for identifier, latency_fields in invalid_latency:
            variant = {
                "id": identifier,
                "name": identifier,
                "status": 200,
                "enabled": True,
                **latency_fields,
            }
            with self.subTest(variant=identifier):
                status, _, body = self.manage(
                    "POST", {"route_id": route_id, "variant": variant}
                )
                self.assertEqual(status, 400, body)
                self.assertIn("error", json.loads(body))

    def test_normal_delayed_and_text_error_scenarios_over_http(self):
        status, headers, body = request(self.base_url + "/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"ok": True})

    def test_random_delay_range_and_trial_elapsed_over_http(self):
        random_variant = {
            "id": "random-delay",
            "name": "随机延迟",
            "status": 200,
            "headers": {},
            "body": {"ok": True, "mode": "random"},
            "latency_mode": "random",
            "latency_min_ms": 180,
            "latency_max_ms": 360,
            "enabled": True,
        }
        status, _, body = self.manage(
            "POST", {"route_id": "GET /health", "variant": random_variant}
        )
        self.assertEqual(status, 201, body)

        for _ in range(2):
            trial_started = time.monotonic()
            status, _, trial_body = request(
                self.base_url + "/_mockdock/try",
                "POST",
                {"method": "GET", "path": "/health", "scenario": "random-delay"},
            )
            trial_elapsed = (time.monotonic() - trial_started) * 1000
            self.assertEqual(status, 200)
            trial = json.loads(trial_body)
            delay_ms = trial["latency_ms"]
            self.assertGreaterEqual(delay_ms, random_variant["latency_min_ms"])
            self.assertLessEqual(delay_ms, random_variant["latency_max_ms"])
            self.assertGreaterEqual(trial["elapsed_ms"], delay_ms - 20)
            self.assertLessEqual(trial["elapsed_ms"], delay_ms + 250)
            self.assertGreaterEqual(trial_elapsed, delay_ms - 20)
            self.assertLessEqual(trial_elapsed, delay_ms + 500)
            self.assertEqual(trial["body"], random_variant["body"])

        started = time.monotonic()
        status, headers, body = request(
            self.base_url + "/health?" + urlencode({"__scenario": "random-delay"})
        )
        elapsed = (time.monotonic() - started) * 1000
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), random_variant["body"])
        self.assertGreaterEqual(elapsed, random_variant["latency_min_ms"] - 20)
        self.assertLessEqual(elapsed, random_variant["latency_max_ms"] + 500)
        server_elapsed = int(headers["X-Mockdock-Response-Time-Ms"])
        self.assertGreaterEqual(server_elapsed, random_variant["latency_min_ms"] - 20)
        self.assertLessEqual(server_elapsed, random_variant["latency_max_ms"] + 250)
        self.assertLessEqual(server_elapsed, elapsed + 100)

        slow = {
            "id": "slow",
            "name": "慢响应",
            "status": 200,
            "headers": {"X-Test-Scene": "slow"},
            "body": {"ok": True, "mode": "slow"},
            "latency_ms": 250,
            "enabled": True,
        }
        status, _, _ = self.manage(
            "POST", {"route_id": "GET /health", "variant": slow}
        )
        self.assertEqual(status, 201)
        started = time.monotonic()
        status, headers, body = request(
            self.base_url + "/health?" + urlencode({"__scenario": "slow"})
        )
        elapsed = time.monotonic() - started
        self.assertGreaterEqual(elapsed, 0.20)
        self.assertLess(elapsed, 1)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), slow["body"])
        self.assertEqual(headers.get("X-Test-Scene"), "slow")
        self.assertEqual(unquote(headers.get("X-Mockdock-Scenario-Name", "")), "慢响应")
        self.assertEqual(headers.get("X-Mockdock-Scenario-Id"), "slow")

        timeout_started = time.monotonic()
        self.ignore_expected_disconnect = True
        try:
            with self.assertRaises(socket.timeout):
                request(
                    self.base_url + "/health?" + urlencode({"__scenario": "slow"}),
                    timeout=0.05,
                )
            self.assertLess(time.monotonic() - timeout_started, 0.20)
            # Let the server finish this delayed response before restoring normal logging.
            time.sleep(0.25)
        finally:
            self.ignore_expected_disconnect = False

        error = {
            "id": "upstream-error",
            "name": "上游故障",
            "status": 503,
            "headers": {"Retry-After": "2"},
            "body": "暂时无法连接上游服务",
            "body_type": "text",
            "latency_ms": 0,
            "enabled": True,
        }
        status, _, _ = self.manage(
            "POST", {"route_id": "GET /health", "variant": error}
        )
        self.assertEqual(status, 201)
        status, headers, body = request(
            self.base_url + "/health?" + urlencode({"__scenario": error["id"]})
        )
        self.assertEqual(status, 503)
        self.assertEqual(body.decode("utf-8"), error["body"])
        self.assertTrue(headers.get("Content-Type", "").startswith("text/plain"))
        self.assertEqual(headers.get("Retry-After"), "2")
        self.assertEqual(unquote(headers.get("X-Mockdock-Scenario-Name", "")), "上游故障")
        self.assertEqual(headers.get("X-Mockdock-Scenario-Id"), "upstream-error")

        status, _, _ = self.manage(
            "PUT",
            {"route_id": "GET /health", "variant_id": error["id"]},
            selected=True,
        )
        self.assertEqual(status, 200)
        status, _, body = request(self.base_url + "/health")
        self.assertEqual(status, 503)
        self.assertEqual(body.decode("utf-8"), error["body"])

        status, _, _ = self.manage(
            "PUT",
            {"route_id": "GET /health", "variant_id": "default"},
            selected=True,
        )
        self.assertEqual(status, 200)
        status, _, body = request(self.base_url + "/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"ok": True})


if __name__ == "__main__":
    unittest.main()
