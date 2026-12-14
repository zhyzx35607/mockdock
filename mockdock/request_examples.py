"""根据 OpenAPI 参数和请求体定义生成试请求使用的示例值。"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlencode


def _resolve(value: Any, document: Mapping[str, Any]) -> Any:
    """展开文档内的 JSON Pointer 引用，并保留引用上的覆盖字段。"""
    resolved = value
    seen: set[str] = set()
    while isinstance(resolved, Mapping):
        reference = resolved.get("$ref")
        if not isinstance(reference, str) or not reference.startswith("#/") or reference in seen:
            break
        seen.add(reference)
        target: Any = document
        for segment in reference[2:].split("/"):
            segment = segment.replace("~1", "/").replace("~0", "~")
            target = target.get(segment) if isinstance(target, Mapping) else None
        if not isinstance(target, Mapping):
            break
        resolved = {**target, **{key: item for key, item in resolved.items() if key != "$ref"}}
    return resolved


def _explicit_example(value: Mapping[str, Any], document: Mapping[str, Any]) -> tuple[bool, Any]:
    if "example" in value:
        return True, value["example"]
    examples = value.get("examples")
    if isinstance(examples, Mapping) and examples:
        first = _resolve(next(iter(examples.values())), document)
        if isinstance(first, Mapping) and "value" in first:
            return True, first["value"]
    if isinstance(examples, list) and examples:
        return True, examples[0]
    if "default" in value:
        return True, value["default"]
    if isinstance(value.get("enum"), list) and value["enum"]:
        return True, value["enum"][0]
    if "const" in value:
        return True, value["const"]
    return False, None


def _sample_schema(
    schema: Any,
    document: Mapping[str, Any],
    name: str = "",
    depth: int = 0,
) -> Any:
    if depth > 12:
        return None
    schema = _resolve(schema, document)
    if not isinstance(schema, Mapping):
        return None

    found, sample = _explicit_example(schema, document)
    if found:
        return sample

    all_of = schema.get("allOf")
    if isinstance(all_of, list) and all_of:
        combined: dict[str, Any] = {}
        for part in all_of:
            value = _sample_schema(part, document, name, depth + 1)
            if isinstance(value, Mapping):
                combined.update(value)
        if combined:
            return combined
    for keyword in ("oneOf", "anyOf"):
        choices = schema.get(keyword)
        if isinstance(choices, list) and choices:
            return _sample_schema(choices[0], document, name, depth + 1)

    kind = schema.get("type")
    if kind == "object" or isinstance(schema.get("properties"), Mapping):
        properties = schema.get("properties", {})
        result = {}
        if isinstance(properties, Mapping):
            for property_name, definition in properties.items():
                if isinstance(definition, Mapping) and definition.get("readOnly"):
                    continue
                result[property_name] = _sample_schema(
                    definition, document, str(property_name), depth + 1
                )
        return result
    if kind == "array":
        return [_sample_schema(schema.get("items", {}), document, name, depth + 1)]
    if kind == "integer":
        if name.lower() in {"limit", "page_size", "pagesize", "per_page"}:
            candidate = 10
        elif name.lower() in {"page", "id", "userid", "user_id", "bookid", "book_id"}:
            candidate = 1
        else:
            candidate = 1
        minimum = schema.get("minimum")
        exclusive_minimum = schema.get("exclusiveMinimum")
        if isinstance(exclusive_minimum, (int, float)) and not isinstance(exclusive_minimum, bool):
            minimum = exclusive_minimum
            exclusive_minimum = True
        if isinstance(minimum, (int, float)):
            lower = math.floor(minimum) + 1 if exclusive_minimum else math.ceil(minimum)
            candidate = max(candidate, lower)
        maximum = schema.get("maximum")
        exclusive_maximum = schema.get("exclusiveMaximum")
        if isinstance(exclusive_maximum, (int, float)) and not isinstance(exclusive_maximum, bool):
            maximum = exclusive_maximum
            exclusive_maximum = True
        if isinstance(maximum, (int, float)):
            upper = math.ceil(maximum) - 1 if exclusive_maximum else math.floor(maximum)
            candidate = min(candidate, upper)
        return candidate
    if kind == "number":
        candidate = 1.0
        minimum = schema.get("minimum")
        exclusive_minimum = schema.get("exclusiveMinimum")
        if isinstance(exclusive_minimum, (int, float)) and not isinstance(exclusive_minimum, bool):
            minimum = exclusive_minimum
            exclusive_minimum = True
        if isinstance(minimum, (int, float)) and (
            candidate < minimum or (exclusive_minimum and candidate <= minimum)
        ):
            candidate = math.nextafter(float(minimum), math.inf) if exclusive_minimum else float(minimum)
        maximum = schema.get("maximum")
        exclusive_maximum = schema.get("exclusiveMaximum")
        if isinstance(exclusive_maximum, (int, float)) and not isinstance(exclusive_maximum, bool):
            maximum = exclusive_maximum
            exclusive_maximum = True
        if isinstance(maximum, (int, float)) and (
            candidate > maximum or (exclusive_maximum and candidate >= maximum)
        ):
            candidate = math.nextafter(float(maximum), -math.inf) if exclusive_maximum else float(maximum)
        return candidate
    if kind == "boolean":
        return True
    if kind == "null":
        return None
    if kind == "string":
        value_format = schema.get("format")
        if value_format == "date":
            return "2024-01-01"
        if value_format == "date-time":
            return "2024-01-01T09:00:00Z"
        if value_format == "time":
            return "09:00:00"
        if value_format == "email":
            return "demo@example.com"
        if value_format == "uuid":
            return "123e4567-e89b-12d3-a456-426614174000"
        if value_format == "uri":
            return "https://example.com"
        lowered_name = name.lower()
        if "email" in lowered_name:
            return "demo@example.com"
        if lowered_name in {"id", "userid", "user_id", "bookid", "book_id"} or lowered_name.endswith("id"):
            return "示例编号"
        if lowered_name in {"name", "title", "username", "author"}:
            return "示例名称"
        if lowered_name in {"q", "query", "keyword", "search"}:
            return "示例关键词"
        return "示例值"
    return {}


def _media_sample(media: Any, document: Mapping[str, Any]) -> tuple[Any, str]:
    if not isinstance(media, Mapping):
        return {}, "application/json"
    found, sample = _explicit_example(media, document)
    if found:
        return sample, "application/json"
    examples = media.get("examples")
    if isinstance(examples, Mapping) and examples:
        first = _resolve(next(iter(examples.values())), document)
        if isinstance(first, Mapping) and "value" in first:
            sample = first["value"]
            return sample, "application/json"
    media_type = "application/json"
    schema = media.get("schema", {})
    return _sample_schema(schema, document), media_type


def _parameter_sample(parameter: Mapping[str, Any], document: Mapping[str, Any]) -> Any:
    found, sample = _explicit_example(parameter, document)
    if found:
        return sample
    content = parameter.get("content")
    if isinstance(content, Mapping) and content:
        return _media_sample(next(iter(content.values())), document)[0]
    return _sample_schema(parameter.get("schema", {}), document, str(parameter.get("name", "")))


def _body_text(body: Any, media_type: str) -> str:
    if media_type == "application/x-www-form-urlencoded" and isinstance(body, Mapping):
        return urlencode(body, doseq=True)
    if "json" in media_type or isinstance(body, (dict, list)):
        return json.dumps(body, ensure_ascii=False, indent=2)
    if isinstance(body, str):
        return body
    return str(body)


def generate_request_example(
    document: Mapping[str, Any], path: str, operation: Mapping[str, Any]
) -> dict[str, Any]:
    """生成一个可直接填入试请求表单的请求示例。"""
    path_item = _resolve(document.get("paths", {}).get(path, {}), document)
    path_parameters = path_item.get("parameters", []) if isinstance(path_item, Mapping) else []
    operation_parameters = operation.get("parameters", [])
    parameters: list[dict[str, Any]] = []
    positions: dict[tuple[str, str], int] = {}

    for raw_parameter in list(path_parameters or []) + list(operation_parameters or []):
        parameter = _resolve(raw_parameter, document)
        if not isinstance(parameter, Mapping):
            continue
        name = parameter.get("name")
        location = parameter.get("in")
        if not isinstance(name, str) or location not in {"path", "query", "header", "cookie"}:
            continue
        default_style = "form" if location in {"query", "cookie"} else "simple"
        style = parameter.get("style", default_style)
        item = {
            "name": name,
            "in": location,
            "required": bool(parameter.get("required") or location == "path"),
            "description": parameter.get("description", ""),
            "value": _parameter_sample(parameter, document),
            "style": style,
            "explode": parameter.get("explode", style == "form"),
        }
        key = (location, name)
        if key in positions:
            parameters[positions[key]] = item
        else:
            positions[key] = len(parameters)
            parameters.append(item)

    result: dict[str, Any] = {"parameters": parameters}
    request_body = _resolve(operation.get("requestBody"), document)
    content = request_body.get("content") if isinstance(request_body, Mapping) else None
    if isinstance(content, Mapping) and content:
        media_type = next(
            (name for name in content if name == "application/json"),
            next((name for name in content if "+json" in name), next(iter(content))),
        )
        body, _ = _media_sample(content[media_type], document)
        result.update(
            body=body,
            body_media_type=media_type,
            body_required=bool(request_body.get("required")),
            body_text=_body_text(body, media_type),
        )
    return result
