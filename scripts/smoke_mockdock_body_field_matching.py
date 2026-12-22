#!/usr/bin/env python3
"""通过真实管理页和 HTTP 请求验证 JSON 字段库存规则。"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from playwright.sync_api import Page, sync_playwright

import smoke_response_sequence as smoke


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_SPEC = ROOT / "examples" / "body_field_matching" / "stock-check.yaml"
ROUTE_ID = "POST /api/stock/check"
EXPECTED = {
    "IN_STOCK": (
        200,
        {
            "sku": "IN_STOCK",
            "available": True,
            "quantity": 12,
            "message": "库存充足",
        },
        "IN_STOCK",
        "rule",
    ),
    "SOLD_OUT": (
        409,
        {
            "sku": "SOLD_OUT",
            "available": False,
            "quantity": 0,
            "message": "商品已售罄",
        },
        "SOLD_OUT",
        "rule",
    ),
    "BACKORDER": (
        400,
        {"code": "UNKNOWN_SKU", "message": "未找到库存信息"},
        "默认响应",
        "default",
    ),
}


def add_rule(page: Page, index: int, name: str, sku: str, variant_id: str) -> None:
    rules_panel = page.locator("#request-response-rules")
    rules_panel.get_by_role("button", name="新增规则").click()
    rule = rules_panel.locator(".rule-card").nth(index)
    rule.get_by_label("规则名称").fill(name)
    condition = rule.locator(".rule-condition").nth(0)
    condition.get_by_label("条件来源").select_option("json")
    condition.get_by_label("条件名称或 JSON 路径").fill("sku")
    condition.get_by_label("条件操作").select_option("equals")
    condition.get_by_label("条件比较值").fill(sku)
    rule.get_by_label("规则返回的响应变体").select_option(variant_id)


def configure_rules(page: Page, base_url: str) -> dict[str, Any]:
    page.goto(base_url, wait_until="domcontentloaded")
    page.locator("#routes button.route").filter(has_text="/api/stock/check").click()
    rules_panel = page.locator("#request-response-rules")
    rules_panel.wait_for()
    if rules_panel.locator(".rule-card").count() != 0:
        raise AssertionError("保存前应没有库存字段规则")

    add_rule(page, 0, "库存充足", "IN_STOCK", "IN_STOCK")
    add_rule(page, 1, "库存售罄", "SOLD_OUT", "SOLD_OUT")
    rules_panel.get_by_label("默认响应").select_option("默认响应")
    rules_panel.get_by_role("button", name="保存规则").click()
    rules_panel.get_by_text("规则和默认响应已保存").wait_for()

    saved = smoke.http_json(f"{base_url}/_mockdock/request-response-rules")[2]
    route = next(item for item in saved["routes"] if item["id"] == ROUTE_ID)
    if len(route["rules"]) != 2:
        raise AssertionError(f"保存后的规则数量错误：{route!r}")
    for rule, expected_name, expected_sku in zip(
        route["rules"], ("库存充足", "库存售罄"), ("IN_STOCK", "SOLD_OUT"), strict=True
    ):
        expected_condition = {
            "source": "json",
            "key": "sku",
            "op": "equals",
            "value": expected_sku,
        }
        if rule["name"] != expected_name or rule["conditions"] != [expected_condition]:
            raise AssertionError(f"页面保存的 JSON 字段规则错误：{rule!r}")
    if route.get("selected") != "默认响应":
        raise AssertionError(f"默认响应没有保存：{route!r}")
    return saved


def verify_request(
    base_url: str,
    sku: str,
    phase: str,
    records: list[dict[str, Any]],
    expected: tuple[int, dict[str, Any], str, str] | None = None,
    rule_id: str | None = None,
) -> None:
    payload = {"sku": sku, "quantity": 1}
    status, headers, body = smoke.http_json(
        f"{base_url}/api/stock/check", method="POST", payload=payload
    )
    expected_status, expected_body, expected_variant, expected_source = expected or EXPECTED[sku]
    result = {
        "phase": phase,
        "method": "POST",
        "path": "/api/stock/check",
        "request": payload,
        "status": status,
        "response_headers": {
            name: headers.get(name)
            for name in (
                "x-mockdock-match-source",
                "x-mockdock-scenario-id",
                "x-mockdock-matched-rule-id",
            )
        },
        "response": body,
    }
    records.append(result)
    if status != expected_status or body != expected_body:
        raise AssertionError(
            f"sku={sku} 返回 HTTP {status} {body!r}，预期 HTTP "
            f"{expected_status} {expected_body!r}"
        )
    if headers.get("x-mockdock-match-source") != expected_source:
        raise AssertionError(f"sku={sku} 的响应来源错误：{headers!r}")
    scenario_id = unquote(headers.get("x-mockdock-scenario-id", ""))
    if scenario_id != expected_variant:
        raise AssertionError(f"sku={sku} 的响应场景错误：{headers!r}")
    if rule_id is not None and headers.get("x-mockdock-matched-rule-id") != rule_id:
        raise AssertionError(f"sku={sku} 的命中规则 ID 错误：{headers!r}")


def record_browser_errors(page: Page, browser_result: dict[str, list[str]]) -> None:
    page.on("pageerror", lambda error: browser_result["page_errors"].append(str(error)))
    page.on(
        "console",
        lambda message: browser_result["console_errors"].append(message.text)
        if message.type == "error"
        else None,
    )
    page.on(
        "response",
        lambda response: browser_result["server_errors"].append(
            f"{response.status} {response.url}"
        )
        if response.status >= 500
        else None,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="启动正式 Mockdock，通过真实浏览器和 HTTP 请求验证 JSON 字段规则。"
    )
    parser.add_argument(
        "--launch",
        action="store_true",
        help="启动正式服务并运行浏览器、HTTP 和重启恢复检查",
    )
    args = parser.parse_args()
    if not args.launch:
        parser.error("请使用 --launch 启动完整实测")

    artifact_directory = smoke.create_artifact_directory("mockdock-body-field-matching")
    records: list[dict[str, Any]] = []
    browser_result: dict[str, list[str]] = {
        "page_errors": [],
        "console_errors": [],
        "server_errors": [],
    }
    process = None
    failure: Exception | None = None
    summary: dict[str, Any] = {"artifacts": str(artifact_directory)}

    with tempfile.TemporaryDirectory(prefix="mockdock-body-field-matching-") as temporary_directory:
        scratch = Path(temporary_directory)
        spec_path = scratch / "stock-check.yaml"
        shutil.copyfile(EXAMPLE_SPEC, spec_path)
        initial_log = artifact_directory / "server.log"
        restarted_log = artifact_directory / "server-restarted.log"
        try:
            process, base_url = smoke.start_server(spec_path, initial_log)
            for sku in ("IN_STOCK", "SOLD_OUT", "BACKORDER"):
                verify_request(
                    base_url,
                    sku,
                    "页面保存前",
                    records,
                    (400, EXPECTED["BACKORDER"][1], "默认响应", "default"),
                )
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    headless=True, args=["--no-sandbox"]
                )
                page = browser.new_page(viewport={"width": 1440, "height": 1050})
                record_browser_errors(page, browser_result)
                saved_rules = configure_rules(page, base_url)
                saved_route = next(
                    item for item in saved_rules["routes"] if item["id"] == ROUTE_ID
                )
                saved_rule_ids = {
                    rule["name"]: rule["id"] for rule in saved_route["rules"]
                }
                page.screenshot(
                    path=str(artifact_directory / "rules-saved.png"), full_page=True
                )
                (artifact_directory / "saved-rules.json").write_text(
                    json.dumps(saved_rules, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )

                for sku in ("IN_STOCK", "SOLD_OUT", "IN_STOCK", "BACKORDER"):
                    rule_name = {"IN_STOCK": "库存充足", "SOLD_OUT": "库存售罄"}.get(sku)
                    verify_request(
                        base_url,
                        sku,
                        "页面保存后",
                        records,
                        rule_id=saved_rule_ids.get(rule_name) if rule_name else None,
                    )

                page.goto("about:blank")
                smoke.stop_server(process)
                process, base_url = smoke.start_server(spec_path, restarted_log)
                page.goto(base_url, wait_until="domcontentloaded")
                page.locator("#routes button.route").filter(
                    has_text="/api/stock/check"
                ).click()
                rules_panel = page.locator("#request-response-rules")
                rules_panel.wait_for()
                if rules_panel.locator(".rule-card").count() != 2:
                    raise AssertionError("重启后页面未恢复两条已保存规则")
                restored = [
                    rules_panel.locator(".rule-card").nth(index)
                    for index in range(2)
                ]
                expected_restored_rules = (
                    ("库存充足", "IN_STOCK", "IN_STOCK"),
                    ("库存售罄", "SOLD_OUT", "SOLD_OUT"),
                )
                for rule, (name, sku, variant_id) in zip(
                    restored, expected_restored_rules, strict=True
                ):
                    if rule.get_by_label("规则名称").input_value() != name:
                        raise AssertionError("重启后规则顺序或名称没有恢复")
                    if rule.get_by_label("条件来源").input_value() != "json":
                        raise AssertionError(f"重启后的 {name} 条件来源错误")
                    if rule.get_by_label("条件名称或 JSON 路径").input_value() != "sku":
                        raise AssertionError(f"重启后的 {name} JSON 字段错误")
                    if rule.get_by_label("条件操作").input_value() != "equals":
                        raise AssertionError(f"重启后的 {name} 比较方式错误")
                    if rule.get_by_label("条件比较值").input_value() != sku:
                        raise AssertionError(f"重启后的 {name} 比较值错误")
                    if rule.get_by_label("规则返回的响应变体").input_value() != variant_id:
                        raise AssertionError(f"重启后的 {name} 响应变体错误")
                if rules_panel.get_by_label("默认响应").input_value() != "默认响应":
                    raise AssertionError("重启后的默认响应没有恢复")
                page.screenshot(
                    path=str(artifact_directory / "restarted.png"), full_page=True
                )
                for sku in ("IN_STOCK", "SOLD_OUT", "BACKORDER"):
                    rule_name = {"IN_STOCK": "库存充足", "SOLD_OUT": "库存售罄"}.get(sku)
                    verify_request(
                        base_url,
                        sku,
                        "重启后",
                        records,
                        rule_id=saved_rule_ids.get(rule_name) if rule_name else None,
                    )

            if any(browser_result.values()):
                raise AssertionError(f"浏览器记录到错误：{browser_result!r}")
            summary.update(
                {
                    "result": "通过",
                    "base_url": base_url,
                    "rules_saved_through_browser": 2,
                    "request_count": len(records),
                    "before_browser_save_requests": 3,
                    "after_browser_save_requests": 4,
                    "verified_skus": [
                        "IN_STOCK -> 200",
                        "SOLD_OUT -> 409",
                        "IN_STOCK -> 200",
                        "BACKORDER -> 400 默认响应",
                    ],
                    "unsaved_skus_used_default": ["IN_STOCK", "SOLD_OUT", "BACKORDER"],
                    "restart_requests_verified": 3,
                    "browser": browser_result,
                }
            )
        except Exception as error:
            failure = error
            summary.update({"result": "失败", "error": str(error), "browser": browser_result})
            print(f"库存 JSON 字段实测失败：{error}", file=sys.stderr)
        finally:
            if process is not None:
                smoke.stop_server(process)
            for source, name in (
                (spec_path, "stock-check.yaml"),
                (spec_path.with_suffix(".response-variants.json"), "saved-variants.json"),
                (
                    spec_path.with_suffix(".response-variants.request-response-rules.json"),
                    "persisted-rules.json",
                ),
            ):
                if source.is_file():
                    shutil.copyfile(source, artifact_directory / name)

    (artifact_directory / "requests-responses.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (artifact_directory / "browser.json").write_text(
        json.dumps(browser_result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (artifact_directory / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"请求响应记录：{artifact_directory / 'requests-responses.json'}")
    print(f"完整产物目录：{artifact_directory}")
    return 1 if failure else 0


if __name__ == "__main__":
    raise SystemExit(main())
