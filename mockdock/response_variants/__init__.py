"""Editable per-route responses for the local mock server."""

from __future__ import annotations

import json
import os
import random
import re
import tempfile
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from mockdock.scenarios import Scenario, list_scenarios


def route_id(route: Mapping[str, Any]) -> str:
    identifier = f"{route['method']} {route['path']}"
    if not route.get("har_imported"):
        return identifier

    query = route.get("query_params", {})
    pairs: list[tuple[str, str]] = []
    if isinstance(query, Mapping):
        for name, values in sorted(query.items(), key=lambda item: str(item[0])):
            if not isinstance(values, (list, tuple)):
                values = [values]
            pairs.extend((str(name), str(value)) for value in values)
    return identifier + "?" + urlencode(pairs)


class VariantConflictError(ValueError):
    """An edit conflicts with the route's existing response variants."""


class ResponseVariantStore:
    """Keep selected route responses in memory and persist edits beside the spec."""

    def __init__(self, routes: list[dict[str, Any]], path: Path | None = None) -> None:
        self.path = path
        self._lock = threading.RLock()
        self._variants: dict[str, list[dict[str, Any]]] = {}
        self._selected: dict[str, str] = {}
        self._implicit_default_routes: set[str] = set()
        self._route_ids = {route_id(route) for route in routes}

        for route in routes:
            self._initialize_route(route)

        if path is not None and path.is_file():
            self._load()

    def register_route(self, route: dict[str, Any]) -> None:
        """Make a newly created route available for response editing."""
        with self._lock:
            identifier = route_id(route)
            if identifier in self._route_ids:
                raise ValueError(f"路由已存在：{identifier}")
            self._route_ids.add(identifier)
            try:
                self._initialize_route(route)
            except BaseException:
                self._route_ids.remove(identifier)
                self._variants.pop(identifier, None)
                self._selected.pop(identifier, None)
                self._implicit_default_routes.discard(identifier)
                raise

    def unregister_route(self, route: dict[str, Any]) -> None:
        """Remove a route registration after a failed route creation."""
        with self._lock:
            identifier = route_id(route)
            self._route_ids.discard(identifier)
            self._variants.pop(identifier, None)
            self._selected.pop(identifier, None)
            self._implicit_default_routes.discard(identifier)

    def _initialize_route(self, route: dict[str, Any]) -> None:
        operation = route["operation"]
        default_response = {
            "status": route["status"],
            "headers": route.get("response_headers", {}),
            "body": route["response_example"],
        }
        extension = operation.get("x-mockdock-scenarios")
        default = extension.get("default") if isinstance(extension, Mapping) else None
        configured = extension.get("scenarios") if isinstance(extension, Mapping) else None
        if isinstance(configured, Mapping) and configured:
            scenarios = list_scenarios(operation, default_response)
        else:
            scenarios = [
                Scenario(
                    "default",
                    "默认响应",
                    route["status"],
                    default_response["headers"],
                    route["response_example"],
                )
            ]
        identifier = route_id(route)
        self._variants[identifier] = [
            {
                "id": item.name,
                "name": item.name,
                "description": item.description,
                "status": item.status,
                "headers": item.headers,
                "body": item.body,
                "latency_ms": 0,
                "latency_mode": "fixed",
                "latency_min_ms": 0,
                "latency_max_ms": 0,
                "enabled": True,
                "body_type": route.get("body_type", "json"),
            }
            for item in scenarios
        ]
        if not isinstance(configured, Mapping) or not configured:
            self._implicit_default_routes.add(identifier)
        names = {item["id"] for item in self._variants[identifier]}
        openapi_default = next(
            (item.name for item in scenarios if item.is_openapi_default), None
        )
        initial = default if str(default) in names else openapi_default
        self._selected[identifier] = (
            str(initial) if initial in names else self._variants[identifier][0]["id"]
        )

    def _load(self) -> None:
        assert self.path is not None
        with self.path.open("r", encoding="utf-8") as handle:
            saved = json.load(handle)
        if not isinstance(saved, dict) or not isinstance(saved.get("routes"), dict):
            raise ValueError(f"响应变体文件格式无效：{self.path}")
        for identifier, entry in saved["routes"].items():
            if identifier not in self._route_ids or not isinstance(entry, dict):
                continue
            variants = entry.get("variants")
            if not isinstance(variants, list) or not variants:
                continue
            existing = {item["id"]: item for item in self._variants[identifier]}
            checked = []
            for item in variants:
                current = (
                    existing.get(str(item.get("id", "")))
                    if isinstance(item, Mapping)
                    else None
                )
                checked.append(self._validate_variant(item, current))
            if len({item["id"] for item in checked}) != len(checked):
                raise ValueError(f"响应变体文件包含重复 ID：{identifier}")
            selected = entry.get("selected")
            enabled_ids = {item["id"] for item in checked if item["enabled"]}
            if not enabled_ids:
                raise ValueError(f"每个路由至少保留一个启用场景：{identifier}")
            if selected not in enabled_ids:
                raise ValueError(f"响应变体文件的当前选择无效：{identifier}")
            self._variants[identifier] = checked
            self._selected[identifier] = selected

    @staticmethod
    def _validate_variant(value: Any, current: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(value, Mapping):
            raise ValueError("响应变体必须是 JSON 对象")
        merged = {**(current or {}), **value}
        raw_identifier = str(merged.get("id", ""))
        is_existing_identifier = current is not None and raw_identifier == current["id"]
        identifier = raw_identifier if is_existing_identifier else raw_identifier.strip()
        name = str(merged.get("name", identifier)).strip()
        status = merged.get("status", 200)
        headers = merged.get("headers", {})
        latency_ms = merged.get("latency_ms", 0)
        latency_mode = merged.get("latency_mode", "fixed")
        latency_min_ms = merged.get("latency_min_ms", 0)
        latency_max_ms = merged.get("latency_max_ms", 0)
        enabled = merged.get("enabled", True)
        body_type = merged.get("body_type", "json")
        if not identifier or (len(identifier) > 100 and not is_existing_identifier):
            raise ValueError("变体 ID 不能为空且不能超过 100 个字符")
        if not name:
            raise ValueError("变体名称不能为空")
        if isinstance(status, bool) or not isinstance(status, int) or not 200 <= status <= 599:
            raise ValueError("HTTP 状态码必须是 200 到 599 之间的整数")
        if isinstance(latency_ms, bool) or not isinstance(latency_ms, int) or not 0 <= latency_ms <= 120000:
            raise ValueError("响应延迟必须是 0 到 120000 毫秒之间的整数")
        if not isinstance(latency_mode, str) or latency_mode not in {"fixed", "random"}:
            raise ValueError("响应延迟模式必须是 fixed 或 random")
        if (
            isinstance(latency_min_ms, bool)
            or not isinstance(latency_min_ms, int)
            or not 0 <= latency_min_ms <= 120000
        ):
            raise ValueError("随机延迟下限必须是 0 到 120000 毫秒之间的整数")
        if (
            isinstance(latency_max_ms, bool)
            or not isinstance(latency_max_ms, int)
            or not 0 <= latency_max_ms <= 120000
        ):
            raise ValueError("随机延迟上限必须是 0 到 120000 毫秒之间的整数")
        if latency_min_ms > latency_max_ms:
            raise ValueError("随机延迟下限不能大于上限")
        if not isinstance(enabled, bool):
            raise ValueError("场景启用状态必须是布尔值")
        if body_type not in {"json", "text"}:
            raise ValueError("响应正文类型必须是 json 或 text")
        if not isinstance(headers, Mapping):
            raise ValueError("响应头必须是 JSON 对象")
        clean_headers: dict[str, str] = {}
        for key, item in headers.items():
            header_name = str(key).strip()
            header_value = str(item)
            if not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", header_name):
                raise ValueError(f"无效的响应头名称：{header_name}")
            if header_name.lower() in {"content-length", "connection", "transfer-encoding"}:
                raise ValueError(f"不允许设置响应头：{header_name}")
            if "\r" in header_value or "\n" in header_value:
                raise ValueError(f"响应头值不能包含换行：{header_name}")
            try:
                header_value.encode("latin-1")
            except UnicodeEncodeError as exc:
                raise ValueError(f"响应头值包含 HTTP 不支持的字符：{header_name}") from exc
            clean_headers[header_name] = header_value
        result = {
            "id": identifier,
            "name": name,
            "description": str(merged.get("description", "")),
            "status": status,
            "headers": clean_headers,
            "body": merged.get("body"),
            "latency_ms": latency_ms,
            "latency_mode": latency_mode,
            "latency_min_ms": latency_min_ms,
            "latency_max_ms": latency_max_ms,
            "enabled": enabled,
            "body_type": body_type,
        }
        if body_type == "text":
            if not isinstance(result["body"], str):
                raise ValueError("文本响应正文必须是字符串")
        else:
            try:
                json.dumps(result["body"], ensure_ascii=False)
            except (TypeError, ValueError) as exc:
                raise ValueError("响应体必须能编码为 JSON") from exc
        return result

    def list_routes(self, routes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    "id": route_id(route),
                    "method": route["method"],
                    "path": route["path"],
                    "summary": route["summary"],
                    "selected": self._selected[route_id(route)],
                    "variants": [dict(item) for item in self._variants[route_id(route)]],
                }
                for route in routes
            ]

    def list_scenarios(self) -> list[dict[str, Any]]:
        """Group enabled response variants into runtime global-scenario options."""
        with self._lock:
            scenarios: dict[str, dict[str, Any]] = {}
            for identifier, variants in self._variants.items():
                if (
                    identifier in self._implicit_default_routes
                    and len(variants) == 1
                    and variants[0]["id"] == "default"
                ):
                    continue
                for variant in variants:
                    if not variant["enabled"]:
                        continue
                    scenario = scenarios.setdefault(
                        variant["id"],
                        {
                            "id": variant["id"],
                            "name": variant["name"],
                            "routes": [],
                        },
                    )
                    scenario["routes"].append(identifier)
            return list(scenarios.values())

    def response(self, identifier: str, *choices: str | None) -> dict[str, Any]:
        with self._lock:
            variants = self._variants[identifier]
            by_id = {item["id"]: item for item in variants if item["enabled"]}
            selected = next(
                (
                    str(choice)
                    for choice in choices
                    if choice is not None and str(choice) in by_id
                ),
                None,
            )
            if selected is None:
                selected = self._selected[identifier]
            return self._sample_latency(by_id[selected])

    def preview(self, identifier: str, value: Any) -> dict[str, Any]:
        """Validate and resolve an unsaved response-variant draft."""
        with self._lock:
            self._require_route(identifier)
            current = None
            if isinstance(value, Mapping):
                draft_id = str(value.get("id", ""))
                current = next(
                    (
                        item
                        for item in self._variants[identifier]
                        if item["id"] == draft_id
                    ),
                    None,
                )
            return self._sample_latency(self._validate_variant(value, current))

    @staticmethod
    def _sample_latency(variant: Mapping[str, Any]) -> dict[str, Any]:
        result = dict(variant)
        if result["latency_mode"] == "random":
            result["latency_ms"] = random.randint(
                result["latency_min_ms"], result["latency_max_ms"]
            )
        return result

    def create(self, identifier: str, value: Any) -> dict[str, Any]:
        with self._lock:
            self._require_route(identifier)
            variant = self._validate_variant(value)
            variants = self._variants[identifier]
            if any(item["id"] == variant["id"] for item in variants):
                raise VariantConflictError(f"变体 ID 已存在：{variant['id']}")
            variants.append(variant)
            try:
                self._save()
            except BaseException:
                variants.pop()
                raise
            return dict(variant)

    def update(self, identifier: str, variant_id: str, value: Any) -> dict[str, Any]:
        with self._lock:
            current = self._find(identifier, variant_id)
            if not isinstance(value, Mapping):
                raise ValueError("响应变体必须是 JSON 对象")
            changes = dict(value)
            changes["id"] = variant_id
            variant = self._validate_variant(changes, current)
            variants = self._variants[identifier]
            index = variants.index(current)
            old_selected = self._selected[identifier]
            enabled_variants = [
                item for item in variants
                if item["id"] != variant_id and item["enabled"]
            ]
            if not variant["enabled"] and not enabled_variants:
                raise VariantConflictError("每个路由至少保留一个启用场景")
            variants[index] = variant
            if old_selected == variant_id and not variant["enabled"]:
                self._selected[identifier] = enabled_variants[0]["id"]
            try:
                self._save()
            except BaseException:
                variants[index] = current
                self._selected[identifier] = old_selected
                raise
            return dict(variant)

    def delete(self, identifier: str, variant_id: str) -> None:
        with self._lock:
            current = self._find(identifier, variant_id)
            variants = self._variants[identifier]
            if len(variants) == 1:
                raise VariantConflictError("每个路由至少保留一个响应变体")
            index = variants.index(current)
            old_selected = self._selected[identifier]
            variants.pop(index)
            if old_selected == variant_id:
                enabled = next((item for item in variants if item["enabled"]), None)
                if enabled is None:
                    variants.insert(index, current)
                    raise VariantConflictError("每个路由至少保留一个启用场景")
                self._selected[identifier] = enabled["id"]
            try:
                self._save()
            except BaseException:
                variants.insert(index, current)
                self._selected[identifier] = old_selected
                raise

    def select(self, identifier: str, variant_id: str) -> dict[str, Any]:
        with self._lock:
            variant = self._find(identifier, variant_id)
            if not variant["enabled"]:
                raise VariantConflictError("不能选择已停用的场景")
            old_selected = self._selected[identifier]
            self._selected[identifier] = variant_id
            try:
                self._save()
            except BaseException:
                self._selected[identifier] = old_selected
                raise
            return dict(variant)

    def _require_route(self, identifier: str) -> None:
        if identifier not in self._route_ids:
            raise KeyError(f"未找到路由：{identifier}")

    def _find(self, identifier: str, variant_id: str) -> dict[str, Any]:
        self._require_route(identifier)
        for variant in self._variants[identifier]:
            if variant["id"] == variant_id:
                return variant
        raise KeyError(f"未找到响应变体：{variant_id}")

    def _save(self) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "routes": {
                identifier: {"selected": self._selected[identifier], "variants": self._variants[identifier]}
                for identifier in sorted(self._route_ids)
            }
        }
        handle_fd, temporary_name = tempfile.mkstemp(
            prefix=self.path.name + ".", suffix=".tmp", dir=self.path.parent
        )
        try:
            with os.fdopen(handle_fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
            os.replace(temporary_name, self.path)
        except BaseException:
            try:
                os.unlink(temporary_name)
            except FileNotFoundError:
                pass
            raise
