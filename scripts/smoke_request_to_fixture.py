#!/usr/bin/env python3
"""通过真实 Mockdock 服务验证请求记录转模拟响应的完整流程。"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mockdock.server import create_server


SPEC = """\
openapi: 3.0.3
info:
  title: 请求转模拟响应冒烟验证
  version: 1.0.0
paths:
  /catalog/search:
    get:
      summary: 搜索目录
      parameters:
        - name: term
          in: query
          schema:
            type: string
        - name: access_token
          in: query
          schema:
            type: string
      responses:
        '200':
          description: 默认搜索结果
          content:
            application/json:
              example:
                items: []
"""


def http_json(
    url: str,
    method: str = "GET",
    payload: object | None = None,
) -> tuple[int, dict[str, str], object]:
    data = (
        None
        if payload is None
        else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    )
    headers = {"Content-Type": "application/json"} if data is not None else {}
    request = Request(url, data=data, method=method, headers=headers)
    try:
        response = urlopen(request, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        response_headers = {
            name.lower(): value for name, value in response.headers.items()
        }
        raw_body = response.read()
        body = json.loads(raw_body.decode("utf-8")) if raw_body else None
        return response.status, response_headers, body


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="mockdock-request-fixture-") as directory:
        spec_path = Path(directory) / "openapi.yaml"
        spec_path.write_text(SPEC, encoding="utf-8")
        server = create_server(spec_path, port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base_url = f"http://127.0.0.1:{server.server_port}"
        request_path = "/catalog/search"
        route_identifier = f"GET {request_path}"
        baseline_body = {"items": []}
        secret = "request-to-fixture-smoke-secret-71f4"
        query = {"term": "bluebird", "access_token": secret}
        request_url = f"{base_url}{request_path}?{urlencode(query)}"

        try:
            status, response_headers, response_body = http_json(request_url)
            if status != 200 or response_body != baseline_body:
                raise AssertionError(
                    f"初始请求未返回默认响应：状态码={status}，正文={response_body!r}"
                )
            if response_headers.get("x-mockdock-match-source") != "default":
                raise AssertionError("初始请求未标记为默认响应")
            print("通过：真实 GET 请求返回 HTTP 200 和默认正文")

            status, _, log_payload = http_json(f"{base_url}/_mockdock/request-log")
            if status != 200 or not isinstance(log_payload, dict):
                raise AssertionError(
                    f"请求日志接口返回异常：状态码={status}，正文={log_payload!r}"
                )
            logged_request = next(
                (
                    item
                    for item in log_payload.get("requests", [])
                    if item.get("method") == "GET"
                    and item.get("path") == request_path
                    and item.get("query", {}).get("term") == [query["term"]]
                    and item.get("query", {}).get("access_token") == "[已脱敏]"
                ),
                None,
            )
            if logged_request is None:
                raise AssertionError(
                    "请求日志中未找到保留普通查询参数并脱敏敏感参数的请求"
                )
            if secret in json.dumps(logged_request, ensure_ascii=False):
                raise AssertionError("请求日志泄露了敏感查询参数的原始值")
            request_id = logged_request.get("id")
            if request_id is None:
                raise AssertionError("请求日志缺少请求 ID")
            print(f"通过：找到请求记录 ID={request_id}，敏感查询参数已脱敏")

            fixture_name = "请求日志冒烟模拟"
            fixture_body = {
                "fixture": "request-to-fixture-smoke-response",
                "items": [{"id": "book-17", "title": "Bluebird"}],
            }
            status, _, fixture_result = http_json(
                f"{base_url}/_mockdock/request-to-fixture",
                "POST",
                {
                    "request_id": request_id,
                    "name": fixture_name,
                    "status": 202,
                    "response_body": fixture_body,
                    "content_type": "application/json",
                },
            )
            if status not in {200, 201}:
                raise AssertionError(
                    f"创建模拟失败：状态码={status}，正文={fixture_result!r}"
                )

            status, _, variants_payload = http_json(
                f"{base_url}/_mockdock/response-variants"
            )
            if status != 200 or not isinstance(variants_payload, dict):
                raise AssertionError(
                    f"响应变体接口返回异常：状态码={status}，正文={variants_payload!r}"
                )
            variant_route = next(
                (
                    route
                    for route in variants_payload.get("routes", [])
                    if route.get("id") == route_identifier
                ),
                {},
            )
            fixture_variant = next(
                (
                    variant
                    for variant in variant_route.get("variants", [])
                    if variant.get("name") == fixture_name
                ),
                None,
            )
            if (
                fixture_variant is None
                or not fixture_variant.get("id")
                or fixture_variant.get("status") != 202
                or fixture_variant.get("body") != fixture_body
                or fixture_variant.get("body_type") != "json"
            ):
                raise AssertionError(f"未正确保存模拟响应：{fixture_variant!r}")

            status, _, rules_payload = http_json(
                f"{base_url}/_mockdock/request-response-rules"
            )
            if status != 200 or not isinstance(rules_payload, dict):
                raise AssertionError(
                    f"请求匹配规则接口返回异常：状态码={status}，正文={rules_payload!r}"
                )
            rules_route = next(
                (
                    route
                    for route in rules_payload.get("routes", [])
                    if route.get("id") == route_identifier
                ),
                {},
            )
            fixture_rule = next(
                (
                    rule
                    for rule in rules_route.get("rules", [])
                    if rule.get("response_variant_id") == fixture_variant["id"]
                ),
                None,
            )
            expected_conditions = [
                {"source": "query", "key": "term", "op": "equals", "value": "bluebird"}
            ]
            if (
                fixture_rule is None
                or not fixture_rule.get("id")
                or fixture_rule.get("conditions") != expected_conditions
            ):
                raise AssertionError(f"未正确保存安全查询参数匹配规则：{fixture_rule!r}")
            serialized_rule = json.dumps(fixture_rule, ensure_ascii=False)
            if secret in serialized_rule or "[已脱敏]" in serialized_rule:
                raise AssertionError("匹配规则包含敏感参数原始值或脱敏占位符")
            print("通过：模拟响应及匹配规则已保存，规则仅使用安全查询参数")

            status, response_headers, response_body = http_json(request_url)
            if status != 202 or response_body != fixture_body:
                raise AssertionError(
                    f"匹配重放结果错误：状态码={status}，正文={response_body!r}；"
                    f"预期状态码=202，正文={fixture_body!r}"
                )
            if response_headers.get("x-mockdock-match-source") != "rule":
                raise AssertionError(
                    "匹配重放未标记为规则命中："
                    f"{response_headers.get('x-mockdock-match-source')!r}"
                )
            if response_headers.get("x-mockdock-matched-rule-id") != fixture_rule["id"]:
                raise AssertionError("匹配重放未返回所保存规则的 ID")
            if (
                response_headers.get("content-type", "").split(";", 1)[0]
                != "application/json"
            ):
                raise AssertionError("匹配重放未返回配置的 JSON 内容类型")
            print("通过：相同请求命中已保存规则，返回 HTTP 202 和配置正文")

            unmatched_query = {**query, "term": "robin"}
            unmatched_url = f"{base_url}{request_path}?{urlencode(unmatched_query)}"
            status, response_headers, response_body = http_json(unmatched_url)
            if status != 200 or response_body != baseline_body:
                raise AssertionError(
                    f"不匹配请求未保留默认响应：状态码={status}，正文={response_body!r}"
                )
            if response_headers.get("x-mockdock-match-source") != "default":
                raise AssertionError("不匹配请求未标记为默认响应")
            if response_headers.get("x-mockdock-matched-rule-id"):
                raise AssertionError("不匹配请求错误地返回了规则命中 ID")
            print("通过：修改查询参数后不命中规则，仍返回 HTTP 200 和原始默认正文")
            print(
                "冒烟验证完成：请求记录、模拟保存、匹配重放及默认响应回退均通过"
            )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    main()
