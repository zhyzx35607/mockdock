"""Project key/value state shared by mock routes."""

from __future__ import annotations

import copy
import json
import os
import re
import tempfile
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import Any


_BODY_PATH = re.compile(r"\{\{request\.body((?:\.[a-zA-Z0-9_-]+)*)\}\}")


def _write_json(path: Path | None, value: Any) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_path = tempfile.mkstemp(
        prefix=path.name + ".", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
        os.replace(temporary_path, path)
    except BaseException:
        try:
            os.unlink(temporary_path)
        except FileNotFoundError:
            pass
        raise


def _json_copy(value: Any) -> Any:
    return copy.deepcopy(value)


def _request_body_value(body: Any, path: str) -> Any:
    value = body
    if path:
        for segment in path[1:].split("."):
            if isinstance(value, Mapping):
                value = value.get(segment)
            elif isinstance(value, list) and segment.isdigit():
                index = int(segment)
                value = value[index] if index < len(value) else None
            else:
                return None
    return _json_copy(value)


def _resolve_templates(value: Any, request_body: Any) -> Any:
    if isinstance(value, dict):
        return {key: _resolve_templates(item, request_body) for key, item in value.items()}
    if isinstance(value, list):
        return [_resolve_templates(item, request_body) for item in value]
    if not isinstance(value, str):
        return value

    exact = _BODY_PATH.fullmatch(value)
    if exact:
        return _request_body_value(request_body, exact.group(1))

    def replace(match: re.Match[str]) -> str:
        resolved = _request_body_value(request_body, match.group(1))
        if isinstance(resolved, (dict, list)):
            return json.dumps(resolved, ensure_ascii=False, separators=(",", ":"))
        return "" if resolved is None else str(resolved)

    return _BODY_PATH.sub(replace, value)


def _normalize_entries(value: Any, kind: str) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise ValueError(f"{kind} 必须是数组")
    normalized = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, dict):
            raise ValueError(f"{kind} 中的每项都必须是 JSON 对象")
        key = item.get("key")
        if not isinstance(key, str) or not key.strip():
            raise ValueError(f"{kind} 中的 key 必须是非空字符串")
        key = key.strip()
        if key in seen:
            raise ValueError(f"{kind} 中的 key 不能重复：{key}")
        seen.add(key)
        if kind == "writes":
            if "value" not in item:
                raise ValueError("每条状态写入都必须包含 value")
            normalized.append({"key": key, "value": _json_copy(item["value"])})
        else:
            alias = item.get("as")
            if not isinstance(alias, str) or not alias.strip():
                raise ValueError("每条状态读取都必须包含非空的 as 字段名")
            normalized.append({"key": key, "as": alias.strip()})
    try:
        json.dumps(normalized, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as error:
        raise ValueError("状态配置必须是有效 JSON") from error
    return normalized


class StatefulScenarioStore:
    """Persist route state rules and mutable project state beside the OpenAPI file."""

    def __init__(
        self,
        routes: list[dict[str, Any]],
        config_path: Path | None = None,
        state_path: Path | None = None,
    ) -> None:
        self.config_path = config_path
        self.state_path = state_path
        self._lock = threading.RLock()
        self._routes = {f"{route['method']} {route['path']}": route for route in routes}
        self._configs: dict[str, dict[str, list[dict[str, Any]]]] = {}
        self._values: dict[str, Any] = {}
        if config_path is not None and config_path.is_file():
            with config_path.open("r", encoding="utf-8") as handle:
                saved = json.load(handle)
            if not isinstance(saved, dict):
                raise ValueError(f"状态路由配置必须是 JSON 对象：{config_path}")
            for identifier, config in saved.items():
                if identifier not in self._routes or not isinstance(config, dict):
                    continue
                self._configs[identifier] = {
                    "writes": _normalize_entries(config.get("writes", []), "writes"),
                    "reads": _normalize_entries(config.get("reads", []), "reads"),
                }
        if state_path is not None and state_path.is_file():
            with state_path.open("r", encoding="utf-8") as handle:
                saved_state = json.load(handle)
            if not isinstance(saved_state, dict):
                raise ValueError(f"项目状态必须是 JSON 对象：{state_path}")
            self._values = saved_state

    def register_route(self, route: dict[str, Any]) -> None:
        with self._lock:
            identifier = f"{route['method']} {route['path']}"
            self._routes[identifier] = route

    def unregister_route(self, route: dict[str, Any]) -> None:
        with self._lock:
            identifier = f"{route['method']} {route['path']}"
            self._routes.pop(identifier, None)
            self._configs.pop(identifier, None)
            self._save_configs()

    def list_routes(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    "id": identifier,
                    "method": route["method"],
                    "path": route["path"],
                    "summary": route.get("summary", ""),
                    **self._copy_config(self._configs.get(identifier)),
                }
                for identifier, route in self._routes.items()
            ]

    def _copy_config(
        self, config: dict[str, list[dict[str, Any]]] | None
    ) -> dict[str, list[dict[str, Any]]]:
        if config is None:
            return {"writes": [], "reads": []}
        return _json_copy(config)

    def _save_configs(self) -> None:
        _write_json(self.config_path, self._configs)

    def replace_config(
        self, identifier: str, writes: Any, reads: Any
    ) -> dict[str, list[dict[str, Any]]]:
        normalized = {
            "writes": _normalize_entries(writes, "writes"),
            "reads": _normalize_entries(reads, "reads"),
        }
        with self._lock:
            if identifier not in self._routes:
                raise KeyError(identifier)
            previous = self._configs.get(identifier)
            if normalized["writes"] or normalized["reads"]:
                self._configs[identifier] = normalized
            else:
                self._configs.pop(identifier, None)
            try:
                self._save_configs()
            except OSError:
                if previous is None:
                    self._configs.pop(identifier, None)
                else:
                    self._configs[identifier] = previous
                raise
            return self._copy_config(self._configs.get(identifier))

    def values(self) -> dict[str, Any]:
        with self._lock:
            return _json_copy(self._values)

    def replace_values(self, values: Any) -> dict[str, Any]:
        if not isinstance(values, dict):
            raise ValueError("values 必须是 JSON 对象")
        try:
            json.dumps(values, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as error:
            raise ValueError("values 必须是有效 JSON") from error
        normalized = _json_copy(values)
        with self._lock:
            previous = self._values
            self._values = normalized
            try:
                _write_json(self.state_path, self._values)
            except OSError:
                self._values = previous
                raise
            return _json_copy(self._values)

    def reset(self) -> dict[str, Any]:
        return self.replace_values({})

    def apply(self, identifier: str, request_body: Any, response_body: Any) -> Any:
        with self._lock:
            config = self._configs.get(identifier)
            if not config:
                return response_body
            updated_values = _json_copy(self._values)
            for write in config["writes"]:
                updated_values[write["key"]] = _resolve_templates(
                    write["value"], request_body
                )
            if updated_values != self._values:
                _write_json(self.state_path, updated_values)
                self._values = updated_values
            if config["reads"]:
                body = _json_copy(response_body)
                if isinstance(body, dict):
                    for read in config["reads"]:
                        if read["key"] in self._values:
                            body[read["as"]] = _json_copy(self._values[read["key"]])
                    return body
            return response_body
