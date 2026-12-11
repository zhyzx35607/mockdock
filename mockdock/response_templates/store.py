"""Persist editable response templates for Mockdock routes."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from mockdock.response_variants import route_id


class ResponseTemplateStore:
    """Keep per-route response templates in memory and beside the API spec."""

    def __init__(self, routes: list[dict[str, Any]], path: Path | None = None) -> None:
        self.path = path
        self._lock = threading.RLock()
        self._route_ids = {route_id(route) for route in routes}
        self._templates: dict[str, dict[str, Any]] = {
            identifier: {"configured": False, "template": None, "body_type": "json"}
            for identifier in self._route_ids
        }
        if path is not None and path.is_file():
            self._load()

    def register_route(self, route: dict[str, Any]) -> None:
        """Make a newly created route available for template editing."""
        with self._lock:
            identifier = route_id(route)
            if identifier in self._route_ids:
                raise ValueError(f"路由已存在：{identifier}")
            self._route_ids.add(identifier)
            self._templates[identifier] = {
                "configured": False,
                "template": None,
                "body_type": "json",
            }

    def unregister_route(self, route: dict[str, Any]) -> None:
        """Remove a route registration after a failed route creation."""
        with self._lock:
            identifier = route_id(route)
            self._route_ids.discard(identifier)
            self._templates.pop(identifier, None)

    def list_routes(self, routes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    "id": route_id(route),
                    "method": route["method"],
                    "path": route["path"],
                    **self._copy_template(self._templates[route_id(route)]),
                }
                for route in routes
            ]

    def get(self, identifier: str) -> dict[str, Any]:
        with self._lock:
            self._require_route(identifier)
            return self._copy_template(self._templates[identifier])

    def replace(
        self, identifier: str, template: Any, body_type: str = "json"
    ) -> dict[str, Any]:
        with self._lock:
            self._require_route(identifier)
            checked = self._validate_template(template, body_type)
            previous = self._templates[identifier]
            self._templates[identifier] = {
                "configured": True,
                "template": checked,
                "body_type": body_type,
            }
            try:
                self._save()
            except BaseException:
                self._templates[identifier] = previous
                raise
            return self._copy_template(self._templates[identifier])

    def clear(self, identifier: str) -> dict[str, Any]:
        with self._lock:
            self._require_route(identifier)
            previous = self._templates[identifier]
            self._templates[identifier] = {
                "configured": False,
                "template": None,
                "body_type": "json",
            }
            try:
                self._save()
            except BaseException:
                self._templates[identifier] = previous
                raise
            return self._copy_template(self._templates[identifier])

    def _load(self) -> None:
        assert self.path is not None
        with self.path.open("r", encoding="utf-8") as handle:
            saved = json.load(handle)
        if not isinstance(saved, dict) or not isinstance(saved.get("routes"), dict):
            raise ValueError(f"响应模板文件格式无效：{self.path}")
        for identifier, entry in saved["routes"].items():
            if identifier not in self._route_ids or not isinstance(entry, dict):
                continue
            if entry.get("configured") is not True:
                continue
            body_type = entry.get("body_type", "json")
            self._templates[identifier] = {
                "configured": True,
                "template": self._validate_template(entry.get("template"), body_type),
                "body_type": body_type,
            }

    @staticmethod
    def _validate_template(template: Any, body_type: Any) -> Any:
        if not isinstance(body_type, str) or body_type not in {"json", "text"}:
            raise ValueError("响应类型必须是 json 或 text")
        if body_type == "text":
            if not isinstance(template, str):
                raise ValueError("文本响应模板必须是字符串")
            return template
        try:
            return json.loads(json.dumps(template, ensure_ascii=False, allow_nan=False))
        except (TypeError, ValueError) as error:
            raise ValueError("JSON 响应模板必须是有效 JSON 值") from error

    @staticmethod
    def _copy_template(template: Mapping[str, Any]) -> dict[str, Any]:
        return json.loads(json.dumps(template, ensure_ascii=False))

    def _require_route(self, identifier: str) -> None:
        if identifier not in self._route_ids:
            raise KeyError(f"未找到路由：{identifier}")

    def _save(self) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "routes": {
                identifier: self._templates[identifier]
                for identifier in sorted(self._route_ids)
            }
        }
        handle_fd, temporary_name = tempfile.mkstemp(
            prefix=self.path.name + ".", suffix=".tmp", dir=self.path.parent
        )
        try:
            with os.fdopen(handle_fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2, allow_nan=False)
                handle.write("\n")
            os.replace(temporary_name, self.path)
        except BaseException:
            try:
                os.unlink(temporary_name)
            except FileNotFoundError:
                pass
            raise
