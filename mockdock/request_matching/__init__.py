"""按顺序匹配请求条件并选择已有响应场景。"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from collections.abc import Mapping
from numbers import Number
from pathlib import Path
from typing import Any

from mockdock.response_variants import route_id


class RequestMatchingStore:
    """保存接口规则，并返回首条满足全部条件的已启用规则。"""

    def __init__(self, routes: list[dict[str, Any]], path: Path | None = None) -> None:
        self.path = path
        self._lock = threading.RLock()
        self._route_ids = {route_id(route) for route in routes}
        self._rules: dict[str, list[dict[str, Any]]] = {
            identifier: [] for identifier in self._route_ids
        }
        self._configured_routes: set[str] = set()
        if path is not None and path.is_file():
            self._load()

    def register_route(self, route: dict[str, Any]) -> None:
        """Make a newly created route available for request rules."""
        with self._lock:
            identifier = route_id(route)
            if identifier in self._route_ids:
                raise ValueError(f"路由已存在：{identifier}")
            self._route_ids.add(identifier)
            self._rules[identifier] = []

    def unregister_route(self, route: dict[str, Any]) -> None:
        """Remove a route registration after a failed route creation."""
        with self._lock:
            identifier = route_id(route)
            self._route_ids.discard(identifier)
            self._rules.pop(identifier, None)
            self._configured_routes.discard(identifier)

    def list_routes(self, routes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    "id": route_id(route),
                    "method": route["method"],
                    "path": route["path"],
                    "summary": route.get("summary", ""),
                    "configured": route_id(route) in self._configured_routes,
                    "rules": [self._copy_rule(rule) for rule in self._rules[route_id(route)]],
                }
                for route in routes
            ]

    def replace(self, identifier: str, rules: Any) -> list[dict[str, Any]]:
        with self._lock:
            self._require_route(identifier)
            if not isinstance(rules, list):
                raise ValueError("规则必须是 JSON 数组")
            checked = [self._validate_rule(rule) for rule in rules]
            if len({rule["id"] for rule in checked}) != len(checked):
                raise ValueError("同一路由下的规则 ID 不能重复")
            previous = self._rules[identifier]
            was_configured = identifier in self._configured_routes
            self._rules[identifier] = checked
            self._configured_routes.add(identifier)
            try:
                self._save()
            except BaseException:
                self._rules[identifier] = previous
                if not was_configured:
                    self._configured_routes.remove(identifier)
                raise
            return [self._copy_rule(rule) for rule in checked]

    def append(
        self, identifier: str, rule: Any, *, prepend: bool = False
    ) -> dict[str, Any]:
        """Add one rule without racing with whole-route rule replacements."""
        with self._lock:
            self._require_route(identifier)
            checked = self._validate_rule(rule)
            rules = self._rules[identifier]
            if any(item["id"] == checked["id"] for item in rules):
                raise ValueError("同一路由下的规则 ID 不能重复")
            was_configured = identifier in self._configured_routes
            if prepend:
                rules.insert(0, checked)
            else:
                rules.append(checked)
            self._configured_routes.add(identifier)
            try:
                self._save()
            except BaseException:
                if prepend:
                    rules.pop(0)
                else:
                    rules.pop()
                if not was_configured:
                    self._configured_routes.remove(identifier)
                raise
            return self._copy_rule(checked)

    def match(
        self,
        identifier: str,
        query: Mapping[str, Any] | None,
        headers: Mapping[str, Any] | Any,
        body: Any,
        path: str | None = None,
    ) -> dict[str, Any] | None:
        with self._lock:
            self._require_route(identifier)
            for rule in self._rules[identifier]:
                if (
                    rule["enabled"]
                    and ("path" not in rule or rule["path"] == path)
                    and all(
                    self._matches(condition, query or {}, headers, body)
                    for condition in rule["conditions"]
                    )
                ):
                    return self._copy_rule(rule)
            return None

    def has_rules(self, identifier: str) -> bool:
        """Return whether rules were configured, even when the list is empty."""
        with self._lock:
            self._require_route(identifier)
            return identifier in self._configured_routes

    def _load(self) -> None:
        assert self.path is not None
        with self.path.open("r", encoding="utf-8") as handle:
            saved = json.load(handle)
        if not isinstance(saved, dict) or not isinstance(saved.get("routes"), dict):
            raise ValueError(f"请求响应规则文件格式无效：{self.path}")
        for identifier, entry in saved["routes"].items():
            if identifier not in self._route_ids or not isinstance(entry, dict):
                continue
            raw_rules = entry.get("rules", [])
            if not isinstance(raw_rules, list):
                raise ValueError(f"请求响应规则必须是数组：{identifier}")
            rules = [self._validate_rule(rule) for rule in raw_rules]
            if len({rule["id"] for rule in rules}) != len(rules):
                raise ValueError(f"请求响应规则包含重复 ID：{identifier}")
            self._rules[identifier] = rules
            if entry.get("configured") is True or rules:
                self._configured_routes.add(identifier)

    @staticmethod
    def _validate_rule(value: Any) -> dict[str, Any]:
        if not isinstance(value, Mapping):
            raise ValueError("规则必须是 JSON 对象")
        identifier = str(value.get("id", "")).strip()
        name = str(value.get("name", "")).strip()
        variant_id = str(value.get("response_variant_id", ""))
        enabled = value.get("enabled", True)
        conditions = value.get("conditions", [])
        path = value.get("path")
        if not identifier or len(identifier) > 100:
            raise ValueError("规则 ID 不能为空且不能超过 100 个字符")
        if not name or len(name) > 100:
            raise ValueError("规则名称不能为空且不能超过 100 个字符")
        if not variant_id.strip():
            raise ValueError("规则必须选择一个响应变体")
        if not isinstance(enabled, bool):
            raise ValueError("规则启停状态必须是布尔值")
        if not isinstance(conditions, list):
            raise ValueError("规则条件必须是 JSON 数组")
        checked_conditions = [
            RequestMatchingStore._validate_condition(condition)
            for condition in conditions
        ]
        result = {
            "id": identifier,
            "name": name,
            "enabled": enabled,
            "response_variant_id": variant_id,
            "conditions": checked_conditions,
        }
        if path is not None:
            if (
                not isinstance(path, str)
                or not path.startswith("/")
                or len(path) > 2048
                or "?" in path
                or "#" in path
                or "\r" in path
                or "\n" in path
            ):
                raise ValueError("规则路径必须是有效的绝对请求路径")
            result["path"] = path
        return result

    @staticmethod
    def _validate_condition(value: Any) -> dict[str, Any]:
        if not isinstance(value, Mapping):
            raise ValueError("规则条件必须是 JSON 对象")
        source = value.get("source")
        operation = value.get("op")
        key = str(value.get("key", "")).strip()
        if not isinstance(source, str) or source not in {"query", "header", "json"}:
            raise ValueError("条件来源必须是 query、header 或 json")
        if not isinstance(operation, str) or operation not in {"equals", "exists", "missing"}:
            raise ValueError("条件操作必须是 equals、exists 或 missing")
        if not key or len(key) > 200:
            raise ValueError("条件名称不能为空且不能超过 200 个字符")
        condition: dict[str, Any] = {"source": source, "key": key, "op": operation}
        if operation == "equals":
            if "value" not in value:
                raise ValueError("等于条件必须填写比较值")
            expected = value["value"]
            if source in {"query", "header"}:
                if isinstance(expected, (Mapping, list)) or expected is None:
                    raise ValueError("查询参数和请求头的比较值必须是字符串或数字")
                expected = str(expected)
            else:
                try:
                    json.dumps(expected, ensure_ascii=False)
                except (TypeError, ValueError) as error:
                    raise ValueError("JSON 字段的比较值必须能编码为 JSON") from error
            condition["value"] = expected
        return condition

    @staticmethod
    def _matches(
        condition: dict[str, Any],
        query: Mapping[str, Any],
        headers: Mapping[str, Any] | Any,
        body: Any,
    ) -> bool:
        source = condition["source"]
        key = condition["key"]
        operation = condition["op"]
        if source == "query":
            actual = query.get(key)
            values = actual if isinstance(actual, (list, tuple)) else [actual]
            values = [str(item) for item in values if item is not None]
            present = bool(values)
            if operation == "exists":
                return present
            if operation == "missing":
                return not present
            return condition["value"] in values
        if source == "header":
            actual, present = RequestMatchingStore._header(headers, key)
        else:
            actual, present = RequestMatchingStore._json_field(body, key)
        if operation == "exists":
            return present
        if operation == "missing":
            return not present
        if source == "header":
            return present and condition["value"] == str(actual)
        return present and RequestMatchingStore._json_equal(actual, condition["value"])

    @staticmethod
    def _header(headers: Mapping[str, Any] | Any, wanted: str) -> tuple[Any, bool]:
        if headers is None:
            return None, False
        if isinstance(headers, Mapping):
            for name, value in headers.items():
                if str(name).lower() == wanted.lower():
                    return value, True
            return None, False
        getter = getattr(headers, "get", None)
        if callable(getter):
            value = getter(wanted)
            if value is not None:
                return value, True
        return None, False

    @staticmethod
    def _json_field(body: Any, key: str) -> tuple[Any, bool]:
        value = body
        for segment in key.split("."):
            if not isinstance(value, Mapping) or segment not in value:
                return None, False
            value = value[segment]
        return value, True

    @staticmethod
    def _json_equal(actual: Any, expected: Any) -> bool:
        if isinstance(actual, bool) or isinstance(expected, bool):
            return type(actual) is type(expected) and actual == expected
        if isinstance(actual, Number) and isinstance(expected, Number):
            return actual == expected
        return type(actual) is type(expected) and actual == expected

    @staticmethod
    def _copy_rule(rule: dict[str, Any]) -> dict[str, Any]:
        return json.loads(json.dumps(rule, ensure_ascii=False))

    def _require_route(self, identifier: str) -> None:
        if identifier not in self._route_ids:
            raise KeyError(f"未找到路由：{identifier}")

    def _save(self) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "routes": {
                identifier: {
                    "configured": identifier in self._configured_routes,
                    "rules": self._rules[identifier],
                }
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
