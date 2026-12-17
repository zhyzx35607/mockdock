"""HTTP smoke test for ordered request-response rules."""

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
  title: 请求响应规则测试
  version: 1.0.0
paths:
  /accounts:
    post:
      x-mockdock-scenarios:
        scenarios:
          alternate:
            body:
              state: alternate
      requestBody:
        content:
          application/json:
            schema:
              type: object
      responses:
        '200':
          description: 默认账户
          content:
            application/json:
              example:
                state: default
  /legacy:
    get:
      x-mockdock-scenarios:
        scenarios:
          alternate:
            body:
              state: alternate
      responses:
        '200':
          description: 旧路由响应
          content:
            application/json:
              example:
                state: legacy
"""


def request_json(url, method="GET", payload=None, headers=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request_headers = dict(headers or {})
    if data is not None:
        request_headers["Content-Type"] = "application/json"
    request = Request(url, data=data, method=method, headers=request_headers)
    try:
        response = urlopen(request, timeout=2)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        return response.status, response.headers, json.loads(raw) if raw else None


class RequestResponseRulesSmokeTest(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory(dir=ROOT)
        self.spec_path = Path(self.tempdir.name) / "openapi.yaml"
        self.spec_path.write_text(SPEC, encoding="utf-8")
        self._start_server()

    def tearDown(self):
        self._stop_server()
        self.tempdir.cleanup()

    def _start_server(self):
        self.server = create_server(self.spec_path, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def _stop_server(self):
        if getattr(self, "server", None) is not None:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(timeout=2)
            self.server = None

    def test_first_match_conditions_default_and_restart(self):
        route_id = "POST /accounts"
        endpoint = self.base_url + "/_mockdock/request-response-rules"
        variants_endpoint = self.base_url + "/_mockdock/response-variants"
        auth_sentinel = "request-rule-auth-sentinel-83afc1"

        for variant_id, name, state in (
            ("complete", "完整账户", "complete"),
            ("incomplete", "资料不完整", "incomplete"),
            ("query-only", "编号账户", "query-only"),
        ):
            status, _, _ = request_json(
                variants_endpoint,
                "POST",
                {
                    "route_id": route_id,
                    "variant": {
                        "id": variant_id,
                        "name": name,
                        "status": 200,
                        "body": {"state": state},
                    },
                },
            )
            self.assertEqual(status, 201)

        rules = [
            {
                "id": "complete-account",
                "name": "完整账户",
                "enabled": True,
                "response_variant_id": "complete",
                "conditions": [
                    {"source": "query", "key": "user_id", "op": "equals", "value": "42"},
                    {"source": "header", "key": "X-Account-Mode", "op": "equals", "value": "live"},
                    {"source": "json", "key": "account.status", "op": "equals", "value": "active"},
                    {"source": "header", "key": "Authorization", "op": "equals", "value": auth_sentinel},
                    {"source": "method", "op": "equals", "value": "POST"},
                ],
            },
            {
                "id": "incomplete-account",
                "name": "资料不完整",
                "enabled": True,
                "response_variant_id": "incomplete",
                "conditions": [
                    {"source": "query", "key": "user_id", "op": "missing"},
                    {"source": "header", "key": "X-Account-Mode", "op": "missing"},
                    {"source": "json", "key": "account.status", "op": "missing"},
                ],
            },
            {
                "id": "query-only-account",
                "name": "编号账户",
                "enabled": True,
                "response_variant_id": "query-only",
                "conditions": [
                    {"source": "query", "key": "user_id", "op": "equals", "value": "42"}
                ],
            },
        ]
        status, _, result = request_json(
            endpoint,
            "PUT",
            {"route_id": route_id, "rules": rules, "default_response_id": "default"},
        )
        self.assertEqual(status, 200)
        self.assertEqual([item["id"] for item in result["rules"]], [item["id"] for item in rules])

        status, _, _ = request_json(
            variants_endpoint,
            "PATCH",
            {"route_id": route_id, "variant_id": "complete", "variant": {"enabled": False}},
        )
        self.assertEqual(status, 409)
        status, _, _ = request_json(
            variants_endpoint,
            "POST",
            {
                "route_id": route_id,
                "variant": {
                    "id": "disabled",
                    "name": "停用场景",
                    "status": 200,
                    "body": {"state": "disabled"},
                    "enabled": False,
                },
            },
        )
        self.assertEqual(status, 201)
        status, _, _ = request_json(
            endpoint,
            "PUT",
            {
                "route_id": route_id,
                "rules": [{
                    "id": "disabled-reference",
                    "name": "引用停用场景",
                    "response_variant_id": "disabled",
                    "conditions": [],
                }],
                "default_response_id": "default",
            },
        )
        self.assertEqual(status, 400)

        status, headers, body = request_json(
            self.base_url + "/accounts?user_id=42",
            "POST",
            {"account": {"status": "active"}},
            {"X-Account-Mode": "live", "Authorization": auth_sentinel},
        )
        self.assertEqual((status, body), (200, {"state": "complete"}))
        self.assertEqual(headers.get("X-Mockdock-Matched-Rule"), "%E5%AE%8C%E6%95%B4%E8%B4%A6%E6%88%B7")
        self.assertEqual(headers.get("X-Mockdock-Response-Name"), "%E5%AE%8C%E6%95%B4%E8%B4%A6%E6%88%B7")
        status, _, request_log = request_json(self.base_url + "/_mockdock/request-log")
        self.assertEqual(status, 200)
        latest = request_log["requests"][0]
        self.assertEqual(latest["response"], {"id": "complete", "name": "完整账户"})
        self.assertEqual(latest["matched_rule"]["id"], "complete-account")
        logged_conditions = latest["matched_rule"]["conditions"]
        self.assertEqual(logged_conditions[:3], rules[0]["conditions"][:3])
        self.assertEqual(logged_conditions[3]["value"], "[已脱敏]")
        self.assertEqual(logged_conditions[4], {"source": "method", "op": "equals", "value": "POST"})
        self.assertEqual(latest["headers"]["Authorization"], "[已脱敏]")
        self.assertNotIn(auth_sentinel, json.dumps(latest, ensure_ascii=False))
        # An explicit one-request variant selector overrides a matching rule.
        status, headers, body = request_json(
            self.base_url + "/accounts?user_id=42",
            "POST",
            {"account": {"status": "active"}},
            {"X-Account-Mode": "live", "X-Mockdock-Variant": "incomplete"},
        )
        self.assertEqual((status, body), (200, {"state": "incomplete"}))
        self.assertIsNone(headers.get("X-Mockdock-Matched-Rule"))

        status, headers, body = request_json(
            self.base_url + "/accounts?user_id=42&__mockdock_variant=query-only",
            "POST",
            {"account": {"status": "active"}},
            {"X-Account-Mode": "live"},
        )
        self.assertEqual((status, body), (200, {"state": "query-only"}))
        self.assertIsNone(headers.get("X-Mockdock-Matched-Rule"))

        status, headers, body = request_json(
            self.base_url + "/accounts",
            "POST",
            {"account": {}},
        )
        self.assertEqual((status, body), (200, {"state": "incomplete"}))
        self.assertEqual(headers.get("X-Mockdock-Matched-Rule"), "%E8%B5%84%E6%96%99%E4%B8%8D%E5%AE%8C%E6%95%B4")

        status, headers, body = request_json(
            self.base_url + "/accounts?user_id=99",
            "POST",
            {"account": {"status": "disabled"}},
            {"X-Account-Mode": "test"},
        )
        self.assertEqual((status, body), (200, {"state": "default"}))
        self.assertIsNone(headers.get("X-Mockdock-Matched-Rule"))
        status, _, request_log = request_json(self.base_url + "/_mockdock/request-log")
        latest = request_log["requests"][0]
        self.assertEqual(status, 200)
        self.assertEqual(latest["response"], {"id": "default", "name": "default"})
        self.assertIsNone(latest["matched_rule"])

        # An explicitly selected scenario overrides automatic request rules.
        status, headers, body = request_json(
            self.base_url + "/accounts?user_id=99&__scenario=alternate",
            "POST",
            {"account": {"status": "disabled"}},
            {"X-Account-Mode": "test"},
        )
        self.assertEqual((status, body), (200, {"state": "alternate"}))
        self.assertEqual(headers.get("X-Mockdock-Scenario-Id"), "alternate")
        self.assertIsNone(headers.get("X-Mockdock-Matched-Rule"))
        status, _, body = request_json(self.base_url + "/legacy?__scenario=alternate")
        self.assertEqual((status, body), (200, {"state": "alternate"}))

        self._stop_server()
        self._start_server()
        status, _, listing = request_json(self.base_url + "/_mockdock/request-response-rules")
        saved = next(item for item in listing["routes"] if item["id"] == route_id)
        self.assertEqual(status, 200)
        self.assertEqual([item["id"] for item in saved["rules"]], [item["id"] for item in rules])
        self.assertEqual(saved["selected"], "default")

        status, headers, body = request_json(
            self.base_url + "/accounts?user_id=42",
            "POST",
            {"account": {"status": "active"}},
            {"X-Account-Mode": "live", "Authorization": auth_sentinel},
        )
        self.assertEqual((status, body), (200, {"state": "complete"}))
        self.assertEqual(headers.get("X-Mockdock-Matched-Rule"), "%E5%AE%8C%E6%95%B4%E8%B4%A6%E6%88%B7")

    def test_disabled_rules_and_saved_default_after_clearing(self):
        rules_endpoint = self.base_url + "/_mockdock/request-response-rules"
        status, _, original = request_json(self.base_url + "/accounts", "POST", {})
        self.assertEqual((status, original), (200, {"state": "default"}))
        disabled = {
            "id": "off", "name": "已停用", "enabled": False,
            "response_variant_id": "alternate", "conditions": [],
        }
        for rules, default_id in (([disabled], "default"), ([], "alternate")):
            status, _, result = request_json(
                rules_endpoint, "PUT",
                {"route_id": "POST /accounts", "rules": rules, "default_response_id": default_id},
            )
            self.assertEqual((status, result["rules"]), (200, rules))
            status, headers, body = request_json(self.base_url + "/accounts", "POST", {})
            self.assertEqual((status, body), (200, {"state": default_id}))
            self.assertEqual(headers.get("X-Mockdock-Match-Source"), "default")
            self.assertNotIn("X-Mockdock-Matched-Rule-Id", headers)

        self._stop_server()
        self._start_server()
        _, _, listing = request_json(self.base_url + "/_mockdock/request-response-rules")
        configured = {route["id"]: route["configured"] for route in listing["routes"]}
        self.assertEqual(configured, {"POST /accounts": True, "GET /legacy": False})
        status, _, body = request_json(self.base_url + "/accounts", "POST", {})
        self.assertEqual((status, body), (200, {"state": "alternate"}))

    def test_method_conditions_use_business_request_method(self):
        rules_endpoint = self.base_url + "/_mockdock/request-response-rules"
        for route_id, method, path, expected_method, state, match_source in (
            ("POST /accounts", "POST", "/accounts", "GET", "default", "default"),
            ("POST /accounts", "POST", "/accounts", "post", "default", "default"),
            ("POST /accounts", "POST", "/accounts", "POST", "alternate", "rule"),
            ("GET /legacy", "GET", "/legacy", "POST", "legacy", "default"),
            ("GET /legacy", "GET", "/legacy", "GET", "alternate", "rule"),
        ):
            with self.subTest(route_id=route_id, expected_method=expected_method):
                conditions = [{"source": "method", "op": "equals", "value": expected_method}]
                rule = {
                    "id": "request-method",
                    "name": "请求方法",
                    "enabled": True,
                    "response_variant_id": "alternate",
                    "conditions": conditions,
                }
                status, _, result = request_json(
                    rules_endpoint,
                    "PUT",
                    {"route_id": route_id, "rules": [rule], "default_response_id": "default"},
                )
                self.assertEqual((status, result["rules"]), (200, [rule]))

                payload = {} if method == "POST" else None
                status, headers, body = request_json(self.base_url + path, method, payload)
                self.assertEqual((status, body), (200, {"state": state}))
                self.assertEqual(headers.get("X-Mockdock-Match-Source"), match_source)
                expected_rule = (
                    {"id": rule["id"], "name": rule["name"]}
                    if match_source == "rule" else None
                )
                if expected_rule is None:
                    self.assertNotIn("X-Mockdock-Matched-Rule-Id", headers)
                else:
                    self.assertEqual(headers.get("X-Mockdock-Matched-Rule-Id"), rule["id"])

                status, _, request_log = request_json(self.base_url + "/_mockdock/request-log")
                self.assertEqual(status, 200)
                latest = request_log["requests"][0]
                self.assertEqual(latest["method"], method)
                response_id = "alternate" if expected_rule is not None else "default"
                self.assertEqual(latest["response"]["id"], response_id)
                self.assertEqual(
                    latest["matched_rule"],
                    {**expected_rule, "conditions": conditions}
                    if expected_rule is not None else None,
                )

                status, _, result = request_json(
                    self.base_url + "/_mockdock/try",
                    "POST",
                    {"method": method, "path": path, "body": payload},
                )
                self.assertEqual((status, result["status"], result["body"]), (200, 200, body))
                self.assertEqual(result["scenario_id"], response_id)
                self.assertEqual(result["match_source"], match_source)
                self.assertEqual(result["matched_rule"], expected_rule)

    def test_invalid_method_conditions_preserve_saved_rules(self):
        rules_endpoint = self.base_url + "/_mockdock/request-response-rules"
        route_id = "POST /accounts"
        rule = {
            "id": "request-method",
            "name": "请求方法",
            "enabled": True,
            "response_variant_id": "alternate",
            "conditions": [{"source": "method", "op": "equals", "value": "POST"}],
        }
        status, _, result = request_json(
            rules_endpoint,
            "PUT",
            {"route_id": route_id, "rules": [rule], "default_response_id": "default"},
        )
        self.assertEqual((status, result["rules"]), (200, [rule]))

        invalid_conditions = [
            {"source": "method", "op": operation, "value": "POST"}
            for operation in ("exists", "missing", "contains")
        ] + [
            {"source": "method", "value": "POST"},
            {"source": "method", "op": "equals"},
        ] + [
            {"source": "method", "op": "equals", "value": value}
            for value in ("", " \t ", None, True, 1, [], {}, "P" * 201)
        ]
        for condition in invalid_conditions:
            with self.subTest(condition=condition):
                status, _, result = request_json(
                    rules_endpoint,
                    "PUT",
                    {
                        "route_id": route_id,
                        "rules": [{**rule, "id": "invalid-method", "conditions": [condition]}],
                        "default_response_id": "alternate",
                    },
                )
                self.assertEqual(status, 400)
                self.assertIn("请求方法", result["error"])

                status, _, listing = request_json(rules_endpoint)
                self.assertEqual(status, 200)
                configured = next(route for route in listing["routes"] if route["id"] == route_id)
                self.assertTrue(configured["configured"])
                self.assertEqual(configured["rules"], [rule])
                self.assertEqual(configured["selected"], "default")

        self._stop_server()
        self._start_server()
        status, _, listing = request_json(self.base_url + "/_mockdock/request-response-rules")
        self.assertEqual(status, 200)
        configured = next(route for route in listing["routes"] if route["id"] == route_id)
        self.assertEqual(configured["rules"], [rule])
        self.assertEqual(configured["selected"], "default")
        status, headers, body = request_json(self.base_url + "/accounts", "POST", {})
        self.assertEqual((status, body), (200, {"state": "alternate"}))
        self.assertEqual(headers.get("X-Mockdock-Matched-Rule-Id"), rule["id"])

    def test_exists_conditions_and_try_request_header_isolation(self):
        route_id = "POST /accounts"
        variants_endpoint = self.base_url + "/_mockdock/response-variants"
        rules_endpoint = self.base_url + "/_mockdock/request-response-rules"
        for variant_id, status_code, body in (
            ("empty", 200, {"orders": []}),
            ("failure", 422, {"error": "账户暂不可用"}),
        ):
            status, _, _ = request_json(
                variants_endpoint,
                "POST",
                {
                    "route_id": route_id,
                    "variant": {
                        "id": variant_id,
                        "name": variant_id,
                        "status": status_code,
                        "body": body,
                    },
                },
            )
            self.assertEqual(status, 201)

        rules = [
            {
                "id": "empty-header",
                "name": "空请求头",
                "response_variant_id": "empty",
                "conditions": [{"source": "header", "key": "X-Empty-Allowed", "op": "exists"}],
            },
            {
                "id": "empty-query",
                "name": "空查询参数",
                "response_variant_id": "empty",
                "conditions": [{"source": "query", "key": "user_id", "op": "exists"}],
            },
            {
                "id": "failure-json",
                "name": "业务失败",
                "response_variant_id": "failure",
                "conditions": [{"source": "json", "key": "request.fail", "op": "exists"}],
            },
        ]
        status, _, _ = request_json(
            rules_endpoint,
            "PUT",
            {"route_id": route_id, "rules": rules, "default_response_id": "default"},
        )
        self.assertEqual(status, 200)

        def post(path, body, headers=None):
            return request_json(self.base_url + path, "POST", body, headers)

        status, headers, body = post("/accounts", {}, {"X-Empty-Allowed": ""})
        self.assertEqual((status, body), (200, {"orders": []}))
        self.assertEqual(headers.get("X-Mockdock-Matched-Rule-Id"), "empty-header")

        status, headers, body = post("/accounts?user_id=", {})
        self.assertEqual((status, body), (200, {"orders": []}))
        self.assertEqual(headers.get("X-Mockdock-Matched-Rule-Id"), "empty-query")

        # null、false、0 和空字符串都是存在的 JSON 字段。
        for value in (None, False, 0, ""):
            with self.subTest(present_value=value):
                status, headers, body = post("/accounts", {"request": {"fail": value}})
                self.assertEqual((status, body), (422, {"error": "账户暂不可用"}))
                self.assertEqual(headers.get("X-Mockdock-Matched-Rule-Id"), "failure-json")

        mock_headers = {"X-Empty-Allowed": ""}
        status, _, result = post("/_mockdock/try", {
            "method": "POST", "path": "/accounts", "body": {}, "headers": mock_headers,
        })
        self.assertEqual((status, result["body"]), (200, {"orders": []}))
        self.assertEqual(result["matched_rule"]["id"], "empty-header")
        self.assertEqual(result["match_source"], "rule")

        status, _, result = post(
            "/_mockdock/try", {"method": "POST", "path": "/accounts", "body": {}}, mock_headers
        )
        self.assertEqual((status, result["body"]), (200, {"state": "default"}))
        self.assertIsNone(result["matched_rule"])
        self.assertEqual(result["match_source"], "default")

        status, _, result = post("/_mockdock/try", {
            "method": "POST", "path": "/accounts", "headers": [],
        })
        self.assertEqual((status, result["error"]), (400, "请求头必须是 JSON 对象"))

    def test_capture_request_log_as_route_scoped_rule(self):
        route_id = "POST /accounts"
        variants_endpoint = self.base_url + "/_mockdock/response-variants"
        rules_endpoint = self.base_url + "/_mockdock/request-response-rules"
        request_url = (
            self.base_url
            + "/accounts?probe=capture-probe&access_token=capture-query-secret"
        )
        request_headers = {
            "X-Rule-Probe": "capture-header",
            "Authorization": "Bearer capture-header-secret",
        }
        request_body = {
            "marker": "capture-body",
            "api_key": "capture-body-secret",
        }

        status, _, _ = request_json(
            variants_endpoint,
            "POST",
            {
                "route_id": route_id,
                "variant": {
                    "id": "capture-source",
                    "name": "捕获来源",
                    "status": 202,
                    "headers": {"X-Capture-Snapshot": "snapshot-header"},
                    "body": {"state": "captured"},
                },
            },
        )
        self.assertEqual(status, 201)
        status, _, _ = request_json(
            variants_endpoint + "/selected",
            "PUT",
            {"route_id": route_id, "variant_id": "capture-source"},
        )
        self.assertEqual(status, 200)

        source_status, source_headers, source_body = request_json(
            request_url, "POST", request_body, request_headers
        )
        self.assertEqual((source_status, source_body), (202, {"state": "captured"}))
        self.assertEqual(source_headers.get("X-Capture-Snapshot"), "snapshot-header")
        status, _, request_log = request_json(self.base_url + "/_mockdock/request-log")
        self.assertEqual(status, 200)
        source_request = request_log["requests"][0]
        self.assertEqual(source_request["method"], "POST")
        self.assertEqual(source_request["path"], "/accounts")
        source_id = source_request["id"]
        source_response = source_request["response"]

        status, _, captured = request_json(
            f"{self.base_url}/_mockdock/request-log/{source_id}/capture-rule",
            "POST",
            {"name": "从请求历史创建"},
        )
        self.assertEqual(status, 201)
        self.assertEqual(set(captured), {"rule", "variant"})
        rule = captured["rule"]
        variant = captured["variant"]
        self.assertEqual(rule["name"], "从请求历史创建")
        self.assertEqual(rule["response_variant_id"], variant["id"])
        self.assertNotEqual(variant["id"], source_response["id"])
        self.assertEqual(variant["status"], source_status)
        self.assertEqual(variant["body"], source_body)
        self.assertEqual(variant["headers"].get("X-Capture-Snapshot"), "snapshot-header")

        conditions = rule["conditions"]
        equals_conditions = {
            (condition["source"], condition["key"], condition["value"])
            for condition in conditions
            if condition.get("op") == "equals"
        }
        self.assertTrue(
            {
                ("query", "probe", "capture-probe"),
                ("header", "X-Rule-Probe", "capture-header"),
                ("json", "marker", "capture-body"),
            }.issubset(equals_conditions)
        )
        self.assertFalse(any(item.get("value") == "[已脱敏]" for item in conditions))
        self.assertFalse(
            any(
                item.get("key", "").lower()
                in {"authorization", "access_token", "api_key"}
                for item in conditions
            )
        )

        status, headers, body = request_json(
            request_url, "POST", request_body, request_headers
        )
        self.assertEqual((status, body), (source_status, source_body))
        self.assertEqual(headers.get("X-Capture-Snapshot"), "snapshot-header")
        self.assertEqual(headers.get("X-Mockdock-Match-Source"), "rule")
        self.assertEqual(headers.get("X-Mockdock-Matched-Rule-Id"), rule["id"])

        status, _, listing = request_json(rules_endpoint)
        self.assertEqual(status, 200)
        routes = {item["id"]: item for item in listing["routes"]}
        self.assertIn(rule["id"], {item["id"] for item in routes[route_id]["rules"]})
        self.assertEqual(routes["GET /legacy"]["rules"], [])

        status, _, missing = request_json(
            self.base_url + "/_mockdock/request-log/987654321/capture-rule",
            "POST",
            {"name": "missing"},
        )
        self.assertEqual(status, 404)
        self.assertIn("error", missing)

        status, _, before_variants = request_json(variants_endpoint)
        self.assertEqual(status, 200)
        account_variants_before = next(
            item for item in before_variants["routes"] if item["id"] == route_id
        )["variants"]
        variant_ids_before = {item["id"] for item in account_variants_before}
        status, _, before_rules = request_json(rules_endpoint)
        self.assertEqual(status, 200)
        account_rules_before = next(
            item for item in before_rules["routes"] if item["id"] == route_id
        )["rules"]
        rule_ids_before = {item["id"] for item in account_rules_before}

        mismatch_status, _, _ = request_json(
            self.base_url + "/accounts?probe=unavailable", "GET"
        )
        self.assertEqual(mismatch_status, 405)
        status, _, request_log = request_json(self.base_url + "/_mockdock/request-log")
        self.assertEqual(status, 200)
        no_snapshot_request = next(
            item
            for item in request_log["requests"]
            if item.get("method") == "GET" and item.get("path") == "/accounts"
        )
        self.assertNotIn("response_details", no_snapshot_request)

        status, _, unavailable = request_json(
            f"{self.base_url}/_mockdock/request-log/{no_snapshot_request['id']}/capture-rule",
            "POST",
            {"name": "无快照请求"},
        )
        self.assertEqual(status, 409)
        self.assertIn("error", unavailable)

        status, _, after_variants = request_json(variants_endpoint)
        self.assertEqual(status, 200)
        account_variants_after = next(
            item for item in after_variants["routes"] if item["id"] == route_id
        )["variants"]
        self.assertEqual({item["id"] for item in account_variants_after}, variant_ids_before)
        status, _, after_rules = request_json(rules_endpoint)
        self.assertEqual(status, 200)
        account_rules_after = next(
            item for item in after_rules["routes"] if item["id"] == route_id
        )["rules"]
        self.assertEqual({item["id"] for item in account_rules_after}, rule_ids_before)


if __name__ == "__main__":
    unittest.main()
