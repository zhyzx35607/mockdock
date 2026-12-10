"""导出可导入的 Postman Collection v2.1。"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from http import HTTPStatus
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

COLLECTION_SCHEMA = "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _route_id(route: Mapping[str, Any]) -> str:
    return f"{str(route.get('method', 'GET')).upper()} {route.get('path', '/')}"


def _query_values(route: Mapping[str, Any]) -> list[tuple[str, str]]:
    examples = route.get("request_examples")
    parameters = examples.get("parameters", []) if isinstance(examples, Mapping) else []
    values: list[tuple[str, str]] = []
    if isinstance(parameters, Sequence) and not isinstance(parameters, (str, bytes)):
        for parameter in parameters:
            if not isinstance(parameter, Mapping) or parameter.get("in") != "query":
                continue
            name = parameter.get("name")
            if not isinstance(name, str) or not name:
                continue
            value = parameter.get("value", "")
            if isinstance(value, list):
                values.extend((name, _as_text(item)) for item in value)
            else:
                values.append((name, _as_text(value)))

    # HAR-imported routes keep their exact query match separately from OpenAPI
    # request examples. Preserve it when there is no generated parameter list.
    if not values:
        query = route.get("match_query") or route.get("query_params")
        if isinstance(query, Mapping):
            for name, raw in query.items():
                if isinstance(raw, list):
                    values.extend((str(name), _as_text(item)) for item in raw)
                else:
                    values.append((str(name), _as_text(raw)))
    return values


def _request_headers(route: Mapping[str, Any], body_media_type: str | None) -> list[dict[str, str]]:
    headers: list[dict[str, str]] = []
    examples = route.get("request_examples")
    parameters = examples.get("parameters", []) if isinstance(examples, Mapping) else []
    cookies: list[tuple[str, str]] = []
    if isinstance(parameters, Sequence) and not isinstance(parameters, (str, bytes)):
        for parameter in parameters:
            if not isinstance(parameter, Mapping):
                continue
            location = parameter.get("in")
            name = parameter.get("name")
            if not isinstance(name, str) or not name:
                continue
            if location == "header":
                headers.append({"key": name, "value": _as_text(parameter.get("value", ""))})
            elif location == "cookie":
                cookies.append((name, _as_text(parameter.get("value", ""))))
    if cookies:
        headers.append({"key": "Cookie", "value": "; ".join(f"{key}={value}" for key, value in cookies)})
    if body_media_type and not any(item["key"].lower() == "content-type" for item in headers):
        headers.append({"key": "Content-Type", "value": body_media_type})
    return headers


def _path_variables(route: Mapping[str, Any]) -> tuple[str, list[dict[str, str]]]:
    path = str(route.get("path", "/")) or "/"
    examples = route.get("request_examples")
    parameters = examples.get("parameters", []) if isinstance(examples, Mapping) else []
    samples: dict[str, str] = {}
    if isinstance(parameters, Sequence) and not isinstance(parameters, (str, bytes)):
        for parameter in parameters:
            if isinstance(parameter, Mapping) and parameter.get("in") == "path" and parameter.get("name"):
                samples[str(parameter["name"])] = _as_text(parameter.get("value", ""))

    variables: list[dict[str, str]] = []

    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        variables.append({"key": key, "value": samples.get(key, "")})
        return ":" + key

    return re.sub(r"\{([^{}]+)\}", replace, path), variables


def _response_examples(route: Mapping[str, Any]) -> list[dict[str, Any]]:
    variants = route.get("variants")
    examples: list[dict[str, Any]] = []
    if isinstance(variants, Sequence) and not isinstance(variants, (str, bytes)):
        for variant in variants:
            if not isinstance(variant, Mapping) or variant.get("enabled", True) is False:
                continue
            body = variant.get("body")
            body_type = variant.get("body_type", "json")
            rendered = body if body_type == "text" and isinstance(body, str) else json.dumps(body, ensure_ascii=False, indent=2)
            headers = [{"key": str(key), "value": _as_text(value)} for key, value in (variant.get("headers", {}) or {}).items()]
            if not any(item["key"].lower() == "content-type" for item in headers):
                headers.append({"key": "Content-Type", "value": "text/plain" if body_type == "text" else "application/json"})
            examples.append({
                "name": str(variant.get("name") or variant.get("id") or "响应示例"),
                "status": str(int(variant.get("status", 200))),
                "body": rendered,
                "headers": headers,
                "preview_language": "text" if body_type == "text" else "json",
            })
    if examples:
        return examples

    body = route.get("response_example")
    if body is None and isinstance(route.get("response_preview"), str):
        try:
            body = json.loads(route["response_preview"])
        except json.JSONDecodeError:
            body = route["response_preview"]
    return [{
        "name": "默认响应",
        "status": str(route.get("status", 200)),
        "body": body if isinstance(body, str) else json.dumps(body, ensure_ascii=False, indent=2),
        "headers": [{"key": "Content-Type", "value": "application/json"}],
        "preview_language": "text" if isinstance(body, str) else "json",
    }]


def _postman_response(example: Mapping[str, Any], original_request: Mapping[str, Any]) -> dict[str, Any]:
    status = str(example.get("status", "200"))
    try:
        code = int(status)
    except (TypeError, ValueError):
        code = 200
    try:
        status_text = HTTPStatus(code).phrase
    except ValueError:
        status_text = str(code)
    return {
        "name": example.get("name", "响应示例"),
        "originalRequest": original_request,
        "status": status_text,
        "code": code,
        "_postman_previewlanguage": example.get("preview_language", "json"),
        "header": list(example.get("headers", [])),
        "cookie": [],
        "body": "" if code in {204, 205, 304} else example.get("body", ""),
    }


def _selected_routes(routes: Sequence[Mapping[str, Any]], route_ids: Sequence[str] | None) -> list[Mapping[str, Any]]:
    if route_ids is None:
        return list(routes)

    # HTTP methods are case-insensitive, but URL paths are not. Normalize only
    # the method portion so selecting ``GET /Users`` never also exports
    # ``GET /users``.
    wanted = set()
    for item in route_ids:
        method, separator, path = str(item).partition(" ")
        wanted.add(f"{method.upper()} {path}" if separator else str(item))
    return [route for route in routes if _route_id(route) in wanted]


def _form_fields(body: Any, media_type: str) -> list[dict[str, str]] | None:
    if isinstance(body, Mapping):
        fields: list[dict[str, str]] = []
        for name, value in body.items():
            values = value if isinstance(value, list) else [value]
            for item in values:
                field = {"key": str(name), "value": _as_text(item)}
                if media_type == "multipart/form-data":
                    field["type"] = "text"
                fields.append(field)
        return fields
    if media_type == "application/x-www-form-urlencoded" and isinstance(body, str):
        parsed = parse_qsl(body, keep_blank_values=True)
        if parsed:
            return [{"key": key, "value": value} for key, value in parsed]
    return None


def export_collection(
    routes: Sequence[Mapping[str, Any]],
    name: str = "Mockdock 接口集合",
    base_url: str = "http://127.0.0.1:8000",
    include_responses: bool = True,
    route_ids: Sequence[str] | None = None,
    *,
    collection_name: str | None = None,
) -> dict[str, Any]:
    """将运行中的路由描述转换为 Postman Collection v2.1 JSON 对象。

    路由项兼容 ``/_mockdock/routes`` 的返回字段，可选带 ``variants`` 和
    ``selected`` 响应场景字段；``route_ids`` 可限制导出的 ``METHOD /path``。
    """
    collection_name = collection_name or name
    collection_name = str(collection_name).strip()
    if not collection_name:
        raise ValueError("集合名称不能为空")
    base = str(base_url).strip().rstrip("/")
    parsed_base = urlsplit(base)
    if parsed_base.scheme not in {"http", "https"} or not parsed_base.netloc:
        raise ValueError("Mock 服务地址必须是有效的 HTTP 或 HTTPS 地址")

    selected = _selected_routes(routes, route_ids)
    if not selected:
        raise ValueError("没有可导出的 Mock 路由")

    items: list[dict[str, Any]] = []
    for route in selected:
        method = str(route.get("method", "GET")).upper()
        path, path_variables = _path_variables(route)
        examples = route.get("request_examples")
        examples = examples if isinstance(examples, Mapping) else {}
        body_present = "body" in examples or route.get("request_example") not in (None, {})
        body = examples.get("body", route.get("request_example"))
        body_media_type = examples.get("body_media_type") if body_present else None
        headers = _request_headers(route, body_media_type)
        query = _query_values(route)

        # Keep a literal address so an imported collection can call the local
        # Mock service immediately without requiring a separate environment.
        base_path = parsed_base.path.rstrip("/")
        route_path = path if path.startswith("/") else "/" + path
        request_path = base_path + route_path
        encoded_query = urlencode(query, doseq=True)
        raw_url = urlunsplit((parsed_base.scheme, parsed_base.netloc, request_path, encoded_query, ""))
        url: dict[str, Any] = {
            "raw": raw_url,
            "protocol": parsed_base.scheme,
            "host": [parsed_base.hostname or ""],
            "path": [part for part in request_path.strip("/").split("/") if part],
        }
        if parsed_base.port is not None:
            url["port"] = str(parsed_base.port)
        if query:
            url["query"] = [{"key": key, "value": value} for key, value in query]
        if path_variables:
            url["variable"] = path_variables

        request: dict[str, Any] = {"method": method, "header": headers, "url": url}
        if body_present:
            media_type = str(body_media_type or "application/json").lower().split(";", 1)[0].strip()
            raw_body = examples.get("body_text")
            if not isinstance(raw_body, str):
                raw_body = body if isinstance(body, str) and "json" not in media_type else json.dumps(body, ensure_ascii=False, indent=2)
            form_mode = {
                "application/x-www-form-urlencoded": "urlencoded",
                "multipart/form-data": "formdata",
            }.get(media_type)
            fields = _form_fields(body, media_type) if form_mode else None
            if form_mode and fields is not None:
                headers = [item for item in headers if item["key"].lower() != "content-type"]
                request["header"] = headers
                request["body"] = {"mode": form_mode, form_mode: fields}
            else:
                request["body"] = {
                    "mode": "raw",
                    "raw": raw_body,
                    "options": {"raw": {"language": "json" if "json" in media_type else "text"}},
                }

        operation = route.get("operation")
        operation_summary = operation.get("summary") if isinstance(operation, Mapping) else None
        item: dict[str, Any] = {
            "name": str(route.get("summary") or operation_summary or _route_id(route)),
            "request": request,
        }
        if include_responses:
            item["response"] = [
                _postman_response(example, request)
                for example in _response_examples(route)
            ]
        items.append(item)

    return {
        "info": {
            "_postman_id": "mockdock-export",
            "name": collection_name,
            "schema": COLLECTION_SCHEMA,
        },
        "item": items,
    }


def export_collection_json(*args: Any, **kwargs: Any) -> str:
    """返回可直接保存为 ``.postman_collection.json`` 的 UTF-8 JSON 文本。"""
    return json.dumps(export_collection(*args, **kwargs), ensure_ascii=False, indent=2)


__all__ = ["COLLECTION_SCHEMA", "export_collection", "export_collection_json"]
