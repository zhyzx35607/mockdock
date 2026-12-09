"""Helpers for validating and resolving multi-request mock workflows."""

from __future__ import annotations

import json
import re
from typing import Any


_STEP_ID = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
_REFERENCE = re.compile(
    r"\{\{\s*steps\.([A-Za-z][A-Za-z0-9_-]*)\.(body|status|headers)(?:\.([A-Za-z0-9_.-]+))?\s*\}\}"
)
_WHOLE_REFERENCE = re.compile(
    r"^\s*\{\{\s*steps\.([A-Za-z][A-Za-z0-9_-]*)\.(body|status|headers)(?:\.([A-Za-z0-9_.-]+))?\s*\}\}\s*$"
)
_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD", "TRACE"}


def validate_sequence(value: Any) -> dict[str, Any]:
    """Validate a sequence document and return its normalized request steps."""
    if not isinstance(value, dict):
        raise ValueError("流程内容必须是 JSON 对象")
    steps = value.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ValueError("流程至少需要一个步骤")

    normalized = []
    identifiers: set[str] = set()
    for index, step in enumerate(steps, start=1):
        label = f"第 {index} 步"
        if not isinstance(step, dict):
            raise ValueError(f"{label}必须是 JSON 对象")
        identifier = step.get("id")
        if not isinstance(identifier, str) or not _STEP_ID.fullmatch(identifier):
            raise ValueError(f"{label}的 id 只能包含英文字母、数字、下划线和连字符，且以字母开头")
        if identifier in identifiers:
            raise ValueError(f"流程步骤 id 重复：{identifier}")
        identifiers.add(identifier)

        method = str(step.get("method", "GET")).upper()
        if method not in _METHODS:
            raise ValueError(f"{label}使用了不支持的请求方法：{method}")
        path = step.get("path")
        if not isinstance(path, str) or not path.startswith("/") or path.startswith("//"):
            raise ValueError(f"{label}的 path 必须是以单个 / 开头的模拟接口路径")

        headers = step.get("headers", {})
        query = step.get("query", {})
        if not isinstance(headers, dict):
            raise ValueError(f"{label}的 headers 必须是 JSON 对象")
        if not isinstance(query, dict):
            raise ValueError(f"{label}的 query 必须是 JSON 对象")
        scenario = step.get("scenario")
        if scenario is not None and not isinstance(scenario, str):
            raise ValueError(f"{label}的 scenario 必须是字符串")

        normalized.append(
            {
                "id": identifier,
                "name": str(step.get("name") or identifier),
                "method": method,
                "path": path,
                "headers": headers,
                "query": query,
                "body": step.get("body"),
                "scenario": scenario,
            }
        )

    return {"name": str(value.get("name") or "接口业务流程"), "steps": normalized}


def interpolate(value: Any, results: dict[str, dict[str, Any]]) -> Any:
    """Resolve ``{{steps.id.body.field}}`` references in JSON request data.

    A whole-string reference retains the referenced JSON value's type. Within a
    larger string, referenced values are converted to compact JSON text.
    """
    if isinstance(value, dict):
        return {key: interpolate(item, results) for key, item in value.items()}
    if isinstance(value, list):
        return [interpolate(item, results) for item in value]
    if not isinstance(value, str):
        return value

    whole = _WHOLE_REFERENCE.fullmatch(value)
    if whole:
        return _resolve_reference(whole, results)

    def replace(match: re.Match[str]) -> str:
        resolved = _resolve_reference(match, results)
        if isinstance(resolved, str):
            return resolved
        return json.dumps(resolved, ensure_ascii=False, separators=(",", ":"))

    return _REFERENCE.sub(replace, value)


def _resolve_reference(
    match: re.Match[str], results: dict[str, dict[str, Any]]
) -> Any:
    step_id, section, field_path = match.groups()
    if step_id not in results:
        raise ValueError(f"模板引用了尚未执行的步骤：{step_id}")
    current: Any = results[step_id]
    for index, segment in enumerate(
        (section + ("." + field_path if field_path else "")).split(".")
    ):
        if isinstance(current, dict):
            key = segment
            if section == "headers" and index == 1:
                key = next(
                    (name for name in current if str(name).lower() == segment.lower()),
                    segment,
                )
            if key in current:
                current = current[key]
                continue
        elif isinstance(current, list) and segment.isdigit() and int(segment) < len(current):
            current = current[int(segment)]
            continue
        raise ValueError(f"步骤 {step_id} 的响应中不存在字段：{segment}")
    return current
