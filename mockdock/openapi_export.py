"""Export Mockdock routes as an OpenAPI 3 document.

The exporter deliberately treats the source document as a template.  Its
metadata and operation details are retained where possible, while ``paths``
and response examples are rebuilt from the routes supplied by the server.
"""

from __future__ import annotations

import copy
import json
import re
from collections.abc import Mapping, Sequence
from typing import Any


HTTP_METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
PARAMETER_LOCATIONS = {"path", "query", "header", "cookie"}
NO_CONTENT_STATUSES = {"204", "205", "304"}
_MISSING = object()


class OpenAPIExportError(ValueError):
    """The source document or route data cannot be exported safely."""


def export_openapi_document(
    document: Mapping[str, Any],
    routes: Sequence[Mapping[str, Any]],
    *,
    title: str | None = None,
    version: str | None = None,
) -> dict[str, Any]:
    """Return an OpenAPI document containing the supplied Mock routes."""

    exported, _warnings = _export(document, routes, title=title, version=version)
    return exported


def export_openapi_with_warnings(
    document: Mapping[str, Any],
    routes: Sequence[Mapping[str, Any]],
    *,
    title: str | None = None,
    version: str | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Return the exported document and non-fatal response warnings."""

    return _export(document, routes, title=title, version=version)


def export_openapi_json(
    document: Mapping[str, Any],
    routes: Sequence[Mapping[str, Any]],
    *,
    title: str | None = None,
    version: str | None = None,
) -> str:
    """Serialize :func:`export_openapi_document` as readable UTF-8 JSON."""

    return json.dumps(
        export_openapi_document(document, routes, title=title, version=version),
        ensure_ascii=False,
        indent=2,
    )


def _export(
    document: Mapping[str, Any],
    routes: Sequence[Mapping[str, Any]],
    *,
    title: str | None,
    version: str | None,
) -> tuple[dict[str, Any], list[str]]:
    if not isinstance(document, Mapping):
        raise OpenAPIExportError("OpenAPI 文档必须是对象")
    if isinstance(routes, (str, bytes, bytearray)) or not isinstance(routes, Sequence):
        raise OpenAPIExportError("Mock 路由必须是非空序列")
    if not routes:
        raise OpenAPIExportError("没有可导出的 Mock 路由")

    try:
        source = copy.deepcopy(dict(document))
        route_values = [copy.deepcopy(dict(route)) if isinstance(route, Mapping) else route for route in routes]
    except (TypeError, ValueError) as exc:
        raise OpenAPIExportError(f"无法复制导出数据：{exc}") from exc

    if not isinstance(source, dict):
        raise OpenAPIExportError("OpenAPI 文档必须是对象")
    source_paths = source.get("paths", {})
    if source_paths is not None and not isinstance(source_paths, Mapping):
        raise OpenAPIExportError("OpenAPI 文档的 paths 必须是对象")
    source_paths = source_paths if isinstance(source_paths, Mapping) else {}

    export_title, export_version = _metadata_values(source, title, version)
    output = source
    output["openapi"] = _valid_openapi_version(source.get("openapi"))
    info = output.get("info")
    if info is None:
        info = {}
    elif not isinstance(info, Mapping):
        raise OpenAPIExportError("OpenAPI 文档的 info 必须是对象")
    info = dict(info)
    info["title"] = export_title
    info["version"] = export_version
    output["info"] = info

    exported_paths: dict[str, Any] = {}
    seen: set[tuple[str, str]] = set()
    warnings: list[str] = []
    for route in route_values:
        if not isinstance(route, Mapping):
            raise OpenAPIExportError("每条 Mock 路由必须是对象")
        method, path = _validate_route_identity(route)
        key = (method, path)
        if key in seen:
            raise OpenAPIExportError(f"存在重复 Mock 路由：{method.upper()} {path}")
        seen.add(key)
        path_item = exported_paths.get(path)
        if path_item is None:
            path_item = _source_path_item(source_paths.get(path))
            exported_paths[path] = path_item
        operation = _build_operation(
            route,
            method,
            path,
            source_paths.get(path),
        )
        operation, route_warnings = _finish_operation(operation, route, method, path)
        warnings.extend(route_warnings)
        path_item[method] = operation

    output["paths"] = exported_paths
    return output, warnings


def _metadata_values(
    source: Mapping[str, Any], title: str | None, version: str | None
) -> tuple[str, str]:
    if title is not None and (not isinstance(title, str) or not title.strip()):
        raise OpenAPIExportError("标题必须是非空文本")
    if version is not None and (not isinstance(version, str) or not version.strip()):
        raise OpenAPIExportError("版本必须是非空文本")
    source_info = source.get("info")
    source_info = source_info if isinstance(source_info, Mapping) else {}
    source_title = source_info.get("title")
    source_version = source_info.get("version")
    selected_title = title if title is not None else (
        source_title if isinstance(source_title, str) and source_title.strip() else "Mockdock API"
    )
    selected_version = version if version is not None else (
        source_version if isinstance(source_version, str) and source_version.strip() else "1.0.0"
    )
    return selected_title, selected_version


def _valid_openapi_version(value: Any) -> str:
    if isinstance(value, str) and re.fullmatch(r"3\.\d+(?:\.\d+)?", value.strip()):
        return value
    return "3.0.3"


def _validate_route_identity(route: Mapping[str, Any]) -> tuple[str, str]:
    method_value = route.get("method")
    if not isinstance(method_value, str) or method_value.lower() not in HTTP_METHODS:
        raise OpenAPIExportError("Mock 路由的 HTTP 方法无效")
    path = route.get("path")
    if not isinstance(path, str) or not path.startswith("/"):
        raise OpenAPIExportError("Mock 路由路径必须以 / 开头")
    if "operation" in route and route["operation"] is not None and not isinstance(route["operation"], Mapping):
        raise OpenAPIExportError("Mock 路由的 operation 必须是对象")
    if "summary" in route and route["summary"] is not None and not isinstance(route["summary"], str):
        raise OpenAPIExportError("Mock 路由的 summary 必须是文本")
    request_examples = route.get("request_examples")
    if request_examples is not None and not isinstance(request_examples, Mapping):
        raise OpenAPIExportError("请求参数示例必须是 JSON 对象")
    variants = route.get("variants")
    if variants is not None and (
        isinstance(variants, (str, bytes, bytearray)) or not isinstance(variants, Sequence)
    ):
        raise OpenAPIExportError("响应变体必须是数组")
    return method_value.lower(), path


def _source_path_item(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        return {}
    return {
        key: copy.deepcopy(item)
        for key, item in value.items()
        if key != "parameters" and str(key).lower() not in HTTP_METHODS
    }


def _build_operation(
    route: Mapping[str, Any],
    method: str,
    path: str,
    source_paths: Any,
) -> dict[str, Any]:
    path_item = source_paths if isinstance(source_paths, Mapping) else {}
    source_operation = path_item.get(method)
    if source_operation is None:
        source_operation = {}
    if not isinstance(source_operation, Mapping):
        raise OpenAPIExportError(f"源文档的 {method.upper()} {path} 操作必须是对象")
    route_operation = route.get("operation")
    operation = dict(copy.deepcopy(source_operation))
    if isinstance(route_operation, Mapping):
        operation.update(copy.deepcopy(dict(route_operation)))

    path_parameters = path_item.get("parameters", [])
    if path_parameters is None:
        path_parameters = []
    operation_parameters = operation.get("parameters", [])
    if operation_parameters is None:
        operation_parameters = []
    if not isinstance(path_parameters, Sequence) or isinstance(path_parameters, (str, bytes, bytearray)):
        raise OpenAPIExportError(f"源文档的路径参数必须是数组：{path}")
    if not isinstance(operation_parameters, Sequence) or isinstance(operation_parameters, (str, bytes, bytearray)):
        raise OpenAPIExportError(f"{method.upper()} {path} 的参数必须是数组")
    operation["parameters"] = [copy.deepcopy(item) for item in path_parameters] + [
        copy.deepcopy(item) for item in operation_parameters
    ]
    summary = route.get("summary")
    if isinstance(summary, str) and summary.strip():
        operation["summary"] = summary
    return operation


def _finish_operation(
    operation: dict[str, Any],
    route: Mapping[str, Any],
    method: str,
    path: str,
) -> tuple[dict[str, Any], list[str]]:
    operation["parameters"] = _merge_parameters(
        operation.get("parameters", []), route, path
    )
    _merge_request_body(operation, route)
    responses, warnings = _build_responses(operation, route, method, path)
    operation["responses"] = responses
    return operation, warnings


def _merge_parameters(
    source_parameters: Any, route: Mapping[str, Any], path: str
) -> list[dict[str, Any]]:
    if not isinstance(source_parameters, Sequence) or isinstance(source_parameters, (str, bytes, bytearray)):
        raise OpenAPIExportError("参数定义必须是数组")
    merged: list[dict[str, Any]] = []
    indexes: dict[tuple[str, str], int] = {}
    for item in source_parameters:
        if not isinstance(item, Mapping):
            raise OpenAPIExportError("参数定义必须是对象")
        parameter = copy.deepcopy(dict(item))
        if "$ref" in parameter and ("name" not in parameter or "in" not in parameter):
            merged.append(parameter)
            continue
        name = parameter.get("name")
        location = parameter.get("in")
        if not isinstance(name, str) or not name:
            raise OpenAPIExportError("参数缺少有效的 name")
        if not isinstance(location, str) or location not in PARAMETER_LOCATIONS:
            raise OpenAPIExportError(f"参数 {name} 的位置无效")
        key = (name, location)
        if key in indexes:
            merged[indexes[key]] = parameter
        else:
            indexes[key] = len(merged)
            merged.append(parameter)

    examples = route.get("request_examples")
    example_parameters: list[Any] = []
    if isinstance(examples, Mapping):
        raw_parameters = examples.get("parameters", [])
        if raw_parameters is None:
            raw_parameters = []
        if not isinstance(raw_parameters, Sequence) or isinstance(raw_parameters, (str, bytes, bytearray)):
            raise OpenAPIExportError("请求参数示例的 parameters 必须是数组")
        example_parameters.extend(raw_parameters)

    for field, location in (("query_params", "query"), ("request_headers", "header"), ("headers", "header")):
        values = route.get(field)
        if not isinstance(values, Mapping):
            continue
        for name, value in values.items():
            if isinstance(value, (list, tuple)):
                for one in value:
                    example_parameters.append({"name": str(name), "in": location, "value": one})
            else:
                example_parameters.append({"name": str(name), "in": location, "value": value})

    for item in example_parameters:
        if not isinstance(item, Mapping):
            raise OpenAPIExportError("请求参数示例必须是对象")
        name = item.get("name")
        location = item.get("in")
        if not isinstance(name, str) or not name:
            raise OpenAPIExportError("请求参数示例缺少有效的 name")
        if not isinstance(location, str) or location not in PARAMETER_LOCATIONS:
            raise OpenAPIExportError(f"请求参数 {name} 的位置无效")
        key = (name, location)
        index = indexes.get(key)
        if index is None:
            parameter: dict[str, Any] = {
                "name": name,
                "in": location,
                "required": True if location == "path" else bool(item.get("required", False)),
                "schema": (
                    copy.deepcopy(item.get("schema"))
                    if isinstance(item.get("schema"), Mapping)
                    else (_infer_schema(_parameter_value(item)) if _parameter_has_value(item) else {"type": "string"})
                ),
            }
            for field in ("description", "style", "explode", "deprecated", "allowEmptyValue", "allowReserved"):
                if field in item:
                    parameter[field] = copy.deepcopy(item[field])
            if _parameter_has_value(item):
                parameter["example"] = copy.deepcopy(_parameter_value(item))
            indexes[key] = len(merged)
            merged.append(parameter)
            continue
        parameter = merged[index]
        if not isinstance(parameter, dict):
            continue
        if location == "path":
            parameter["required"] = True
        if _parameter_has_value(item):
            parameter["example"] = copy.deepcopy(_parameter_value(item))
        for field in ("description", "style", "explode"):
            if field in item and field not in parameter:
                parameter[field] = copy.deepcopy(item[field])
        if "schema" not in parameter and isinstance(item.get("schema"), Mapping):
            parameter["schema"] = copy.deepcopy(item["schema"])
        if "schema" not in parameter:
            parameter["schema"] = _infer_schema(_parameter_value(item)) if _parameter_has_value(item) else {"type": "string"}

    placeholders = re.findall(r"\{([^{}]+)\}", path)
    for placeholder in placeholders:
        key = (placeholder, "path")
        index = indexes.get(key)
        if index is None:
            indexes[key] = len(merged)
            merged.append(
                {
                    "name": placeholder,
                    "in": "path",
                    "required": True,
                    "schema": {"type": "string"},
                }
            )
        else:
            parameter = merged[index]
            if isinstance(parameter, dict):
                parameter["required"] = True
                parameter.setdefault("schema", {"type": "string"})
    return merged


def _parameter_has_value(item: Mapping[str, Any]) -> bool:
    return "value" in item or "example" in item


def _parameter_value(item: Mapping[str, Any]) -> Any:
    return item["value"] if "value" in item else item.get("example")


def _infer_schema(value: Any) -> dict[str, Any]:
    if isinstance(value, bool):
        return {"type": "boolean"}
    if isinstance(value, int):
        return {"type": "integer"}
    if isinstance(value, float):
        return {"type": "number"}
    if isinstance(value, Mapping):
        return {"type": "object"}
    if isinstance(value, (list, tuple)):
        return {"type": "array"}
    if value is None:
        return {"nullable": True}
    return {"type": "string"}


def _merge_request_body(operation: dict[str, Any], route: Mapping[str, Any]) -> None:
    source_body = operation.get("requestBody")
    if source_body is not None and not isinstance(source_body, Mapping):
        raise OpenAPIExportError("requestBody 必须是对象")
    request_body = copy.deepcopy(dict(source_body)) if isinstance(source_body, Mapping) else {}
    source_content = request_body.get("content", {})
    if source_content is None:
        source_content = {}
    if not isinstance(source_content, Mapping):
        raise OpenAPIExportError("requestBody 的 content 必须是对象")
    content: dict[str, Any] = copy.deepcopy(dict(source_content))

    examples = route.get("request_examples")
    examples = examples if isinstance(examples, Mapping) else {}
    has_request_body = False
    body_value: Any = _MISSING
    body_text: Any = _MISSING
    media_type: Any = _MISSING
    body_required: Any = _MISSING
    body_type: Any = _MISSING
    if "body" in route:
        has_request_body = True
        body_value = route.get("body")
    if "body_text" in route:
        has_request_body = True
        body_text = route.get("body_text")
    if "body_media_type" in route:
        media_type = route.get("body_media_type")
    if "body_required" in route:
        body_required = route.get("body_required")
    if "body_type" in route:
        body_type = route.get("body_type")
    if "body" in examples:
        has_request_body = True
        body_value = examples.get("body")
    if "body_text" in examples:
        has_request_body = True
        body_text = examples.get("body_text")
    if "body_media_type" in examples:
        media_type = examples.get("body_media_type")
    if "body_required" in examples:
        body_required = examples.get("body_required")
    if "body_type" in examples:
        body_type = examples.get("body_type")

    if not has_request_body and "request_example" in route:
        candidate = route.get("request_example")
        if "requestBody" in operation or candidate not in ({}, None):
            has_request_body = True
            body_value = candidate

    if not has_request_body:
        if content:
            request_body["content"] = content
            operation["requestBody"] = request_body
        elif source_body is not None:
            request_body["content"] = content
            operation["requestBody"] = request_body
        else:
            operation.pop("requestBody", None)
        if body_required is not _MISSING:
            request_body["required"] = bool(body_required)
        return

    if body_text is not _MISSING:
        raw = body_text
        if not isinstance(raw, str):
            body_value = raw
        else:
            body_value = _parse_body_text(raw, media_type, body_type)
    elif body_value is _MISSING:
        body_value = None

    if not isinstance(media_type, str) or not media_type.strip():
        if content:
            media_type = _preferred_media_type(content)
        elif body_type == "text":
            media_type = "text/plain"
        elif isinstance(body_value, str):
            media_type = "application/json" if _looks_like_json(body_value) else "text/plain"
        else:
            media_type = "application/json"
    media_type = media_type.strip()
    existing_media = content.get(media_type)
    if not isinstance(existing_media, Mapping):
        existing_media = {}
    media = copy.deepcopy(dict(existing_media))
    media["example"] = copy.deepcopy(body_value)
    if "schema" not in media:
        media["schema"] = _infer_schema(body_value)
    content[media_type] = media
    request_body["content"] = content
    if body_required is not _MISSING:
        request_body["required"] = bool(body_required)
    operation["requestBody"] = request_body


def _preferred_media_type(content: Mapping[str, Any]) -> str:
    if "application/json" in content:
        return "application/json"
    for key in content:
        if isinstance(key, str) and key.endswith("+json"):
            return key
    return str(next(iter(content), "application/json"))


def _parse_body_text(value: str, media_type: Any, body_type: Any) -> Any:
    should_parse = body_type != "text" and (
        isinstance(media_type, str)
        and (media_type.split(";", 1)[0].strip() == "application/json" or media_type.endswith("+json"))
        or _looks_like_json(value)
    )
    if should_parse:
        try:
            return json.loads(value)
        except (TypeError, ValueError):
            return value
    return value


def _looks_like_json(value: str) -> bool:
    stripped = value.strip()
    if not stripped:
        return False
    if stripped[0] in "[{\"" or stripped in {"true", "false", "null"}:
        return True
    if re.fullmatch(r"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?", stripped):
        return True
    return False


def _build_responses(
    operation: Mapping[str, Any],
    route: Mapping[str, Any],
    method: str,
    path: str,
) -> tuple[dict[str, Any], list[str]]:
    source_responses = operation.get("responses", {})
    if source_responses is None:
        source_responses = {}
    if not isinstance(source_responses, Mapping):
        raise OpenAPIExportError(f"{method.upper()} {path} 的 responses 必须是对象")
    route_status = _normalize_status(route.get("status"), "200")
    variants_value = route.get("variants")
    enabled_variants: list[dict[str, Any]] = []
    if isinstance(variants_value, Sequence) and not isinstance(variants_value, (str, bytes, bytearray)):
        for index, item in enumerate(variants_value):
            if not isinstance(item, Mapping):
                raise OpenAPIExportError("响应变体必须是对象")
            if item.get("enabled", True) is False:
                continue
            variant = copy.deepcopy(dict(item))
            variant.setdefault("id", f"variant-{index + 1}")
            variant["status"] = _normalize_status(variant.get("status"), route_status)
            enabled_variants.append(variant)

    response_example = route.get("response_example", _MISSING)
    preview = route.get("response_preview", _MISSING)
    parsed_preview = _parse_preview(preview)
    response_example_configured = route.get("response_example_configured")
    if response_example_configured is False:
        # The server keeps an empty object as the runtime fallback for routes
        # without a configured response. Do not mistake that fallback (or its
        # serialized preview) for a user-provided example.
        response_example = _MISSING
        parsed_preview = _MISSING
    warnings: list[str] = []
    candidates: list[dict[str, Any]] = []
    selected_id = route.get("selected")
    selected_variant: dict[str, Any] | None = None
    if enabled_variants:
        if isinstance(selected_id, Mapping):
            selected_id = selected_id.get("id")
        if selected_id is not None:
            selected_variant = next(
                (item for item in enabled_variants if str(item.get("id")) == str(selected_id)), None
            )
        if selected_variant is None:
            selected_variant = enabled_variants[0]
        candidates.extend(
            {
                "id": str(item.get("id", f"variant-{index + 1}")),
                "name": item.get("name"),
                "description": item.get("description"),
                "status": _normalize_status(item.get("status"), route_status),
                "headers": item.get("headers", {}),
                "body": item.get("body", _MISSING),
                "body_type": item.get("body_type", route.get("body_type")),
                "selected": item is selected_variant,
            }
            for index, item in enumerate(enabled_variants)
        )
    else:
        body = response_example if response_example is not _MISSING else parsed_preview
        candidates.append(
            {
                "id": "default",
                "name": None,
                "description": None,
                "status": route_status,
                "headers": route.get("response_headers", {}),
                "body": body,
                "body_type": route.get("body_type"),
                "selected": True,
            }
        )

    grouped: dict[str, list[dict[str, Any]]] = {}
    for candidate in candidates:
        grouped.setdefault(candidate["status"], []).append(candidate)
    responses: dict[str, Any] = {}
    for status, status_candidates in grouped.items():
        responses[status] = _build_response(
            status,
            status_candidates,
            source_responses,
            route,
        )
        if not any(item["body"] is not _MISSING and item["body"] is not None for item in status_candidates):
            if status not in NO_CONTENT_STATUSES:
                warnings.append(f"{method.upper()} {path} 缺少响应示例，已导出空响应。")
    return responses, warnings


def _build_response(
    status: str,
    candidates: list[dict[str, Any]],
    source_responses: Mapping[str, Any],
    route: Mapping[str, Any],
) -> dict[str, Any]:
    source = source_responses.get(status)
    if source is None:
        source = source_responses.get("default")
    source = source if isinstance(source, Mapping) else {}
    response: dict[str, Any] = {
        key: copy.deepcopy(value)
        for key, value in source.items()
        if key not in {"$ref", "description", "headers", "content"}
    }
    description = source.get("description")
    if not isinstance(description, str) or not description.strip():
        selected = next((item for item in candidates if item.get("selected")), candidates[0])
        variant_description = selected.get("description")
        description = variant_description if isinstance(variant_description, str) and variant_description.strip() else _default_response_description(status)
    response["description"] = description
    selected = next((item for item in candidates if item.get("selected")), candidates[0])
    selected_headers = selected.get("headers")
    if not isinstance(selected_headers, Mapping):
        selected_headers = route.get("response_headers", {})
    if isinstance(selected_headers, Mapping) and selected_headers:
        response["headers"] = _response_headers(selected_headers)

    if status in NO_CONTENT_STATUSES:
        if len(candidates) > 1:
            response["x-mockdock-variants"] = _variant_metadata(candidates)
        return response

    content: dict[str, Any] = {}
    ordered_candidates = [selected] + [item for item in candidates if item is not selected]
    for candidate in ordered_candidates:
        body = candidate.get("body", _MISSING)
        if body is _MISSING or body is None:
            continue
        media_type = _response_media_type(candidate, route)
        media = content.setdefault(media_type, {})
        if "example" not in media:
            media["example"] = copy.deepcopy(body)
    if content:
        response["content"] = content
    if len(candidates) > 1:
        response["x-mockdock-variants"] = _variant_metadata(candidates)
    return response


def _variant_metadata(candidates: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for candidate in candidates:
        item: dict[str, Any] = {"id": candidate.get("id"), "status": candidate.get("status")}
        for field in ("name", "description", "headers", "body", "body_type"):
            value = candidate.get(field, _MISSING)
            if value is not _MISSING:
                item[field] = copy.deepcopy(value)
        result.append(item)
    return result


def _response_media_type(candidate: Mapping[str, Any], route: Mapping[str, Any]) -> str:
    headers = candidate.get("headers")
    if not isinstance(headers, Mapping):
        headers = route.get("response_headers")
    if isinstance(headers, Mapping):
        for name, value in headers.items():
            if str(name).lower() == "content-type" and isinstance(value, str) and value.strip():
                return value.split(";", 1)[0].strip()
    body_type = candidate.get("body_type")
    if isinstance(body_type, str) and body_type.lower() in {"text", "plain", "string"}:
        return "text/plain"
    body = candidate.get("body", _MISSING)
    if isinstance(body, str):
        return "application/json" if _looks_like_json(body) else "text/plain"
    return "application/json"


def _response_headers(headers: Mapping[str, Any]) -> dict[str, Any]:
    output: dict[str, Any] = {}
    for name, value in headers.items():
        if not isinstance(name, str) or not name:
            continue
        if isinstance(value, Mapping) and any(
            key in value for key in ("schema", "content", "example", "examples", "description", "deprecated", "required")
        ):
            header = copy.deepcopy(dict(value))
            header.setdefault("schema", {"type": "string"})
            output[name] = header
            continue
        header = {"schema": _infer_schema(value), "example": copy.deepcopy(value)}
        output[name] = header
    return output


def _parse_preview(value: Any) -> Any:
    if value is _MISSING:
        return _MISSING
    if not isinstance(value, str):
        return copy.deepcopy(value)
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return value


def _normalize_status(value: Any, fallback: str = "200") -> str:
    if isinstance(value, bool):
        return fallback
    if isinstance(value, int) and 100 <= value <= 599:
        return str(value)
    if isinstance(value, str) and value.isdigit() and 100 <= int(value) <= 599:
        return str(int(value))
    return fallback


def _default_response_description(status: str) -> str:
    descriptions = {
        "200": "请求成功",
        "201": "创建成功",
        "202": "请求已接受",
        "204": "无内容",
        "400": "请求无效",
        "401": "未授权",
        "403": "禁止访问",
        "404": "资源不存在",
        "500": "服务器错误",
    }
    return descriptions.get(status, f"HTTP {status} 响应")

