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

    def test_empty_rules_keep_selected_default_across_restart(self):
        rules_endpoint = self.base_url + "/_mockdock/request-response-rules"

        scenario_url = self.base_url + "/accounts?__scenario=alternate"
        status, _, body = request_json(scenario_url, "POST", {})
        self.assertEqual((status, body), (200, {"state": "alternate"}))

        status, _, result = request_json(
            rules_endpoint,
            "PUT",
            {"route_id": "POST /accounts", "rules": [], "default_response_id": "default"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["rules"], [])

        self._stop_server()
        self._start_server()
        status, _, body = request_json(self.base_url + "/accounts", "POST", {})
        self.assertEqual((status, body), (200, {"state": "default"}))

        status, _, body = request_json(
            self.base_url + "/accounts?__scenario=alternate", "POST", {}
        )
        self.assertEqual((status, body), (200, {"state": "alternate"}))

    def test_request_content_selects_business_responses_and_rule_order(self):
        route_id = "POST /accounts"
        variants_endpoint = self.base_url + "/_mockdock/response-variants"
        rules_endpoint = self.base_url + "/_mockdock/request-response-rules"
        for variant_id, body in (
            ("orders", {"orders": [{"id": "order-42"}]}),
            ("empty", {"orders": []}),
            ("failure", {"error": "账户暂不可用"}),
        ):
            status, _, _ = request_json(
                variants_endpoint,
                "POST",
                {"route_id": route_id, "variant": {
                    "id": variant_id,
                    "name": variant_id,
                    "status": 422 if variant_id == "failure" else 200,
                    "body": body,
                }},
            )
            self.assertEqual(status, 201)

        rules = [
            {
                "id": "user-42",
                "name": "用户 42 的订单",
                "response_variant_id": "orders",
                "conditions": [
                    {"source": "query", "key": "user_id", "op": "equals", "value": "42"},
                    {"source": "header", "key": "X-Account-Mode", "op": "equals", "value": "demo"},
                    {"source": "json", "key": "account.id", "op": "equals", "value": 42},
                ],
            },
            {
                "id": "identified-user",
                "name": "已识别用户",
                "response_variant_id": "empty",
                "conditions": [
                    {"source": "query", "key": "user_id", "op": "exists"},
                ],
            },
            {
                "id": "empty-by-header",
                "name": "空订单演示",
                "response_variant_id": "empty",
                "conditions": [
                    {"source": "header", "key": "X-Account-Mode", "op": "equals", "value": "empty"},
                    {"source": "header", "key": "X-Empty-Allowed", "op": "exists"},
                ],
            },
            {
                "id": "failure-by-body",
                "name": "业务失败演示",
                "response_variant_id": "failure",
                "conditions": [
                    {"source": "json", "key": "request.fail", "op": "exists"},
                ],
            },
        ]

        def configure(ordered_rules):
            status, _, result = request_json(
                rules_endpoint,
                "PUT",
                {"route_id": route_id, "rules": ordered_rules, "default_response_id": "default"},
            )
            self.assertEqual(status, 200)
            self.assertEqual(
                [rule["id"] for rule in result["rules"]],
                [rule["id"] for rule in ordered_rules],
            )

        def post(path, body, headers=None):
            return request_json(self.base_url + path, "POST", body, headers)

        configure(rules)
        status, headers, body = post(
            "/accounts?user_id=42",
            {"account": {"id": 42}},
            {"X-Account-Mode": "demo"},
        )
        self.assertEqual((status, body), (200, {"orders": [{"id": "order-42"}]}))
        self.assertEqual(headers.get("X-Mockdock-Matched-Rule-Id"), "user-42")
        self.assertEqual(headers.get("X-Mockdock-Match-Source"), "rule")

        empty_headers = {"X-Account-Mode": "empty", "X-Empty-Allowed": ""}
        status, headers, body = post("/accounts", {}, empty_headers)
        self.assertEqual((status, body), (200, {"orders": []}))
        self.assertEqual(headers.get("X-Mockdock-Matched-Rule-Id"), "empty-by-header")

        status, headers, body = post("/accounts?user_id=", {})
        self.assertEqual((status, body), (200, {"orders": []}))
        self.assertEqual(headers.get("X-Mockdock-Matched-Rule-Id"), "identified-user")

        # null、false、0 和空字符串都是存在的 JSON 字段。
        for value in (None, False, 0, ""):
            with self.subTest(present_value=value):
                status, headers, body = post("/accounts", {"request": {"fail": value}})
                self.assertEqual((status, body), (422, {"error": "账户暂不可用"}))
                self.assertEqual(headers.get("X-Mockdock-Matched-Rule-Id"), "failure-by-body")

        # 管理试请求使用正文中的模拟头，并返回具体命中结果。
        status, _, result = post("/_mockdock/try", {
            "method": "POST", "path": "/accounts", "body": {}, "headers": empty_headers,
        })
        self.assertEqual((status, result["body"]), (200, {"orders": []}))
        self.assertEqual(result["matched_rule"]["id"], "empty-by-header")
        self.assertEqual(result["match_source"], "rule")

        status, _, result = post("/_mockdock/try", {
            "method": "POST", "path": "/accounts", "body": {},
        }, empty_headers)
        self.assertEqual((status, result["body"]), (200, {"state": "default"}))
        self.assertIsNone(result["matched_rule"])
        self.assertEqual(result["match_source"], "default")

        # 调整顺序后，范围更广的存在条件先命中。
        configure([rules[1], rules[0], rules[2], rules[3]])
        status, headers, body = post(
            "/accounts?user_id=42",
            {"account": {"id": 42}},
            {"X-Account-Mode": "demo"},
        )
        self.assertEqual((status, body), (200, {"orders": []}))
        self.assertEqual(headers.get("X-Mockdock-Matched-Rule-Id"), "identified-user")

        status, headers, body = post("/accounts?other_id=99", {})
        self.assertEqual((status, body), (200, {"state": "default"}))
        self.assertEqual(headers.get("X-Mockdock-Match-Source"), "default")

        # 没有配置规则的路由保留原来的响应。
        status, _, body = request_json(self.base_url + "/legacy")
        self.assertEqual((status, body), (200, {"state": "legacy"}))


if __name__ == "__main__":
    unittest.main()
