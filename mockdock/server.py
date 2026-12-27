"""Run a small HTTP mock server from an OpenAPI document."""

from __future__ import annotations

import json
import os
import re
import secrets
import tempfile
import threading
import time
import unicodedata
from copy import deepcopy
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import (
    parse_qs,
    parse_qsl,
    quote,
    unquote,
    unquote_plus,
    urlencode,
    urlsplit,
)
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

import yaml
from mockdock.scenario_sequences import interpolate, validate_sequence
from mockdock.openapi_contract_diff import compare_openapi_documents

from mockdock.request_examples import generate_request_example
from mockdock.response_variants import ResponseVariantStore, VariantConflictError, route_id
from mockdock.response_templates import render_template
from mockdock.response_templates.store import ResponseTemplateStore
from mockdock.request_matching import RequestMatchingStore
from mockdock.ordered_response_playback import OrderedResponsePlaybackStore
from mockdock.stateful_scenarios import StatefulScenarioStore
from mockdock.stateful_collections import StatefulCollectionStore
from mockdock.acceptance_cases import load_cases, run_cases, save_cases, validate_cases
from mockdock.curl_import import parse_curl
from mockdock.code_snippets import generate_code_examples
from mockdock.redaction import (
    REDACTED_VALUE,
    is_sensitive_name as _is_sensitive_example_name,
    redact_sensitive_fields as _redact_curl_example,
)
from mockdock.request_history_replay import (
    RequestReplayError,
    prepare_request_replay,
    redact_replay_body,
    redact_request_replay,
)
from mockdock.webhook import playground
from mockdock.webhook_capture import WebhookCaptureStore
from mockdock.workbuddy import WorkBuddyStore, build_chat_completion_response

HTTP_METHODS = {"get", "post", "put", "patch", "delete", "options", "head", "trace"}
REQUEST_LOG_LIMIT = 200
REQUEST_LOG_BODY_LIMIT = 64 * 1024
MAX_ROUTE_DELAY_MS = 120000
_BINARY_REQUEST_MIME_TYPES = {
    "application/octet-stream",
    "application/pdf",
    "application/zip",
    "application/gzip",
    "application/x-gzip",
    "application/x-tar",
    "application/x-bzip",
    "application/x-bzip2",
    "application/x-7z-compressed",
    "application/x-rar-compressed",
    "application/x-protobuf",
    "application/protobuf",
    "application/msgpack",
    "application/cbor",
    "application/wasm",
}
_SENSITIVE_TEXT_LINE = re.compile(
    r"^(?P<prefix>\s*['\"]?(?P<key>[\w.-]+)['\"]?\s*[:=]\s*)(?P<value>[^\r\n]*)$",
    re.MULTILINE,
)


class _LocalReplayRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, request, file, code, message, headers, new_url):
        return None


class _GlobalScenarioState:
    def __init__(self, scenario: str | None = None):
        self._scenario = scenario
        self._lock = threading.RLock()

    def get(self) -> str | None:
        with self._lock:
            return self._scenario

    def set(self, scenario: str | None) -> str | None:
        with self._lock:
            self._scenario = scenario
            return self._scenario


def _request_log_body_capture(raw: bytes, content_type: str) -> dict[str, Any]:
    media_type = content_type.split(";", 1)[0].strip().lower()
    is_json = media_type == "application/json" or media_type.endswith("+json")

    def unavailable(reason: str) -> dict[str, Any]:
        return {
            "body": None,
            "body_type": "json" if is_json else "text",
            "body_replayable": False,
            "body_replay_reason": reason,
        }

    if not raw:
        return {
            "body": None,
            "body_type": "none",
            "body_replayable": True,
            "body_replay_reason": None,
        }
    if len(raw) > REQUEST_LOG_BODY_LIMIT:
        return unavailable("请求体超过日志保存上限，无法安全重放")

    if (
        media_type in _BINARY_REQUEST_MIME_TYPES
        or media_type.startswith(("image/", "audio/", "video/", "font/", "multipart/"))
    ):
        return unavailable("请求体属于二进制或多部分内容，无法安全重放")

    is_text = media_type.startswith("text/") or media_type in {
        "application/xml",
        "application/x-www-form-urlencoded",
    } or media_type.endswith("+xml")
    if media_type.startswith("application/") and not (is_json or is_text):
        return unavailable("未知的 application 请求体类型，无法确认其文本编码，无法安全重放")

    if is_json:
        try:
            parsed = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return unavailable("请求体不是有效 JSON，无法安全重放")
        if isinstance(parsed, str):
            return unavailable("JSON 字符串正文没有字段名，无法安全识别并脱敏敏感值")
        return {
            "body": _redact_curl_example(parsed),
            "body_type": "json",
            "body_replayable": True,
            "body_replay_reason": None,
        }

    if media_type == "application/x-www-form-urlencoded":
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return unavailable("请求体不是有效的 UTF-8 文本，无法安全重放")
        if _contains_request_log_control_characters(text):
            return unavailable("请求体包含控制字符，无法安全重放")
        try:
            fields = parse_qsl(text, keep_blank_values=True)
        except (UnicodeDecodeError, ValueError):
            return unavailable("表单请求体无法安全解析，无法安全重放")
        safe_fields = [
            (name, REDACTED_VALUE if _is_sensitive_example_name(name) else value)
            for name, value in fields
        ]
        return {
            "body": urlencode(safe_fields),
            "body_type": "text",
            "body_replayable": True,
            "body_replay_reason": None,
        }

    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        parsed_as_json = False
    else:
        parsed_as_json = not media_type
    if parsed_as_json:
        if isinstance(parsed, str):
            return unavailable("JSON 字符串正文没有字段名，无法安全识别并脱敏敏感值")
        return {
            "body": _redact_curl_example(parsed),
            "body_type": "json",
            "body_replayable": True,
            "body_replay_reason": None,
        }

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return unavailable("请求体不是有效的 UTF-8 文本，无法安全重放")
    if _contains_request_log_control_characters(text):
        return unavailable("请求体包含控制字符，无法安全重放")

    if "&" in text:
        safe_segments = []
        for segment in text.split("&"):
            name, separator, value = segment.partition("=")
            if separator and _is_sensitive_example_name(unquote_plus(name)):
                segment = name + separator + REDACTED_VALUE
            safe_segments.append(segment)
        text = "&".join(safe_segments)

    def redact_sensitive_line(match: re.Match[str]) -> str:
        if not _is_sensitive_example_name(match.group("key")):
            return match.group(0)
        return match.group("prefix") + REDACTED_VALUE

    return {
        "body": _SENSITIVE_TEXT_LINE.sub(redact_sensitive_line, text),
        "body_type": "text",
        "body_replayable": True,
        "body_replay_reason": None,
    }


def _contains_request_log_control_characters(text: str) -> bool:
    return any(
        unicodedata.category(character) == "Cc" and character not in "\r\n\t"
        for character in text
    )


def _redact_rule_conditions(conditions: Any) -> Any:
    if not isinstance(conditions, list):
        return _redact_curl_example(conditions)
    safe_conditions = []
    for condition in conditions:
        if not isinstance(condition, dict):
            safe_conditions.append(_redact_curl_example(condition))
            continue
        safe_condition = _redact_curl_example(condition)
        source = condition.get("source")
        key = condition.get("key", "")
        sensitive = (
            _is_sensitive_example_name(key)
            if source in {"query", "header"}
            else source == "json"
            and any(
                _is_sensitive_example_name(part) for part in str(key).split(".")
            )
        )
        if sensitive and "value" in condition:
            safe_condition["value"] = REDACTED_VALUE
        safe_conditions.append(safe_condition)
    return safe_conditions


def _resolve_ref(value: Any, document: dict[str, Any]) -> Any:
    if not isinstance(value, dict):
        return value
    ref = value.get("$ref")
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return value
    target: Any = document
    for segment in ref[2:].split("/"):
        target = target.get(segment.replace("~1", "/").replace("~0", "~"), {}) if isinstance(target, dict) else {}
    if isinstance(target, dict):
        return {**target, **{key: item for key, item in value.items() if key != "$ref"}}
    return target


def _sample(schema: Any, document: dict[str, Any], depth: int = 0) -> Any:
    if depth > 8:
        return None
    schema = _resolve_ref(schema, document)
    if not isinstance(schema, dict):
        return None
    if "example" in schema:
        return schema["example"]
    if "default" in schema:
        return schema["default"]
    if schema.get("enum"):
        return schema["enum"][0]
    if "const" in schema:
        return schema["const"]
    kind = schema.get("type")
    if kind == "object" or "properties" in schema:
        return {
            name: _sample(prop, document, depth + 1)
            for name, prop in schema.get("properties", {}).items()
        }
    if kind == "array":
        return [_sample(schema.get("items", {}), document, depth + 1)]
    if kind == "string":
        return schema.get("format", "") if schema.get("format") in {"date", "date-time", "uuid", "email"} else "string"
    if kind == "integer":
        return 0
    if kind == "number":
        return 0.0
    if kind == "boolean":
        return True
    if kind == "null":
        return None
    return {}


def _media_example(media: Any, document: dict[str, Any]) -> Any:
    if not isinstance(media, dict):
        return {}
    if "example" in media:
        return media["example"]
    examples = media.get("examples")
    if isinstance(examples, dict) and examples:
        first = _resolve_ref(next(iter(examples.values())), document)
        if isinstance(first, dict) and "value" in first:
            return first["value"]
    return _sample(media.get("schema", {}), document)


def _operation_sample(operation: dict[str, Any], document: dict[str, Any], key: str) -> Any:
    body = operation.get(key, {})
    body = _resolve_ref(body, document)
    if not isinstance(body, dict):
        return {}
    content = body.get("content", {})
    if not isinstance(content, dict) or not content:
        return {}
    media = content.get("application/json") or next(iter(content.values()))
    return _media_example(media, document)


def _response(operation: dict[str, Any], document: dict[str, Any]) -> tuple[int, Any, bool]:
    responses = operation.get("responses", {})
    if not isinstance(responses, dict) or not responses:
        return 200, {}, False
    status = next((code for code in ("200", "201", "202", "default") if code in responses), next(iter(responses)))
    response = _resolve_ref(responses[status], document)
    status_code = int(status) if str(status).isdigit() else 200
    if not isinstance(response, dict):
        return status_code, {}, False
    content = response.get("content")
    has_example = False
    if isinstance(content, dict):
        for media in content.values():
            media = _resolve_ref(media, document)
            if not isinstance(media, dict):
                continue
            if "example" in media:
                has_example = True
                break
            examples = media.get("examples")
            if isinstance(examples, dict) and any(
                isinstance(resolved_example := _resolve_ref(example, document), dict)
                and "value" in resolved_example
                for example in examples.values()
            ):
                has_example = True
                break
            schema = _resolve_ref(media.get("schema", {}), document)
            if isinstance(schema, dict) and any(
                key in schema
                for key in ("type", "properties", "enum", "const", "default", "example", "allOf", "oneOf", "anyOf")
            ):
                has_example = True
                break
    return status_code, _operation_sample({"response": response}, document, "response"), has_example


def _route_pattern(path: str) -> re.Pattern[str]:
    parts = re.split(r"(\{[^/{}]+\})", path)
    pattern = "".join(r"[^/]+" if part.startswith("{") and part.endswith("}") else re.escape(part) for part in parts)
    return re.compile("^" + pattern + "/?$")


def _route_path_params(route: dict[str, Any], path: str) -> dict[str, str]:
    route_parts = route["path"].strip("/").split("/") if route["path"].strip("/") else []
    path_parts = path.strip("/").split("/") if path.strip("/") else []
    return {
        part[1:-1]: unquote(value)
        for part, value in zip(route_parts, path_parts)
        if part.startswith("{") and part.endswith("}")
    }


def _build_routes(document: dict[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(document, dict):
        raise TypeError("OpenAPI 文档必须是对象")
    if "paths" not in document:
        raise ValueError("OpenAPI 文档缺少有效的 paths 定义")
    paths = document["paths"]
    if not isinstance(paths, dict):
        raise TypeError("OpenAPI 文档的 paths 必须是对象")
    routes = []
    for path, path_item in paths.items():
        if not isinstance(path_item, dict):
            continue
        for method, operation in path_item.items():
            if method.lower() not in HTTP_METHODS or not isinstance(operation, dict):
                continue
            status, response_example, response_example_configured = _response(operation, document)
            routes.append(
                {
                    "method": method.upper(),
                    "path": path,
                    "summary": operation.get("summary") or operation.get("description") or "",
                    "request_example": _operation_sample(operation, document, "requestBody"),
                    "request_examples": generate_request_example(document, path, operation),
                    "response_example": response_example,
                    "response_example_configured": response_example_configured,
                    "status": status,
                    "pattern": _route_pattern(path),
                    "operation": operation,
                }
            )
    if not routes:
        raise ValueError("OpenAPI 文档中没有可用的 HTTP 路由")
    return routes


def _load_routes(spec_path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    with spec_path.open("r", encoding="utf-8") as handle:
        document = yaml.safe_load(handle)
    return document, _build_routes(document)


def _json_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8")


def _query_mapping(query: Any) -> dict[str, list[str]]:
    if not isinstance(query, dict):
        return {}
    return {
        str(name): [str(item) for item in (values if isinstance(values, list) else [values])]
        for name, values in query.items()
    }


def _har_body_type(entry: dict[str, Any], content_type: str) -> str:
    body_type = entry.get("body_type")
    if body_type in {"json", "text"}:
        return body_type
    media_type = content_type.split(";", 1)[0].strip().lower()
    return "json" if media_type == "application/json" or media_type.endswith("+json") else "text"


def _har_route(entry: dict[str, Any]) -> dict[str, Any]:
    path = str(entry["path"])
    body = entry["response_body"]
    content_type = str(entry.get("content_type") or "application/json")
    body_type = _har_body_type(entry, content_type)
    return {
        "method": str(entry["method"]).upper(),
        "path": path,
        "summary": "HAR 导入路由",
        "request_example": {},
        "response_example": body,
        "response_preview": json.dumps(body, ensure_ascii=False, separators=(",", ":")),
        "status": int(entry["status"]),
        "pattern": _route_pattern(path),
        "operation": {},
        "query_params": _query_mapping(entry.get("query")),
        "content_type": content_type,
        "response_headers": {"Content-Type": content_type},
        "body_type": body_type,
        "har_imported": True,
    }


def _load_har_routes(store_path: Path | None) -> list[dict[str, Any]]:
    if store_path is None or not store_path.exists():
        return []
    with store_path.open("r", encoding="utf-8") as handle:
        saved = json.load(handle)
    entries = saved.get("routes", []) if isinstance(saved, dict) else []
    if not isinstance(entries, list):
        raise ValueError(f"HAR 路由保存文件格式错误：{store_path}")
    return [_har_route(entry) for entry in entries]


def _curl_request_examples(request: dict[str, Any]) -> dict[str, Any]:
    parameters = []
    query = request.get("query", {})
    if isinstance(query, dict):
        for name, values in query.items():
            if _is_sensitive_example_name(name):
                continue
            values = values if isinstance(values, list) else [values]
            parameters.extend(
                {"name": str(name), "in": "query", "value": value}
                for value in values
                if isinstance(value, (str, int, float, bool))
            )

    headers = request.get("headers", {})
    content_type = ""
    if isinstance(headers, dict):
        for name, value in headers.items():
            if not isinstance(name, str) or not isinstance(value, str):
                continue
            if name.lower() == "content-type":
                content_type = value
            if not _is_sensitive_example_name(name):
                parameters.append({"name": name, "in": "header", "value": value})

    examples: dict[str, Any] = {"parameters": parameters}
    body_text = request.get("body_text")
    if isinstance(body_text, str) and body_text:
        try:
            body = json.loads(body_text)
        except json.JSONDecodeError:
            # Free-form bodies can contain credentials that cannot be safely
            # identified by field name, so only expose structured JSON samples.
            pass
        else:
            body = _redact_curl_example(body)
            examples["body"] = body
            examples["body_text"] = json.dumps(body, ensure_ascii=False, indent=2)
            if content_type:
                examples["body_media_type"] = content_type
    return examples


def _curl_route(
    method: str, path: str, request: dict[str, Any] | None = None
) -> dict[str, Any]:
    summary = "curl 导入接口"
    return {
        "method": method,
        "path": path,
        "summary": summary,
        "request_example": {},
        "request_examples": _curl_request_examples(request or {}),
        "response_example": {},
        "status": 200,
        "pattern": _route_pattern(path),
        "operation": {"summary": summary},
        "curl_imported": True,
    }


def _load_curl_routes(store_path: Path | None) -> list[dict[str, Any]]:
    if store_path is None or not store_path.exists():
        return []
    with store_path.open("r", encoding="utf-8") as handle:
        saved = json.load(handle)
    entries = saved.get("routes", []) if isinstance(saved, dict) else []
    if not isinstance(entries, list):
        raise ValueError(f"curl 路由保存文件格式错误：{store_path}")
    routes = []
    seen: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError(f"curl 路由保存文件格式错误：{store_path}")
        method, path = _validate_curl_route(entry.get("method"), entry.get("path"))
        route = _curl_route(method, path)
        identifier = route_id(route)
        if identifier in seen:
            raise ValueError(f"curl 路由保存文件包含重复路由：{identifier}")
        seen.add(identifier)
        routes.append(route)
    return routes


def _persist_curl_routes(store_path: Path | None, routes: list[dict[str, Any]]) -> str:
    if store_path is None:
        return "仅保存在当前进程中"
    # Keep only the routing fields. curl headers, query values and bodies can
    # contain credentials or personal data and are not needed to replay a mock.
    payload = json.dumps(
        {
            "routes": [
                {"method": route["method"], "path": route["path"]}
                for route in routes
                if route.get("curl_imported")
            ]
        },
        ensure_ascii=False,
        indent=2,
    )
    store_path.parent.mkdir(parents=True, exist_ok=True)
    handle_fd, temporary_name = tempfile.mkstemp(
        prefix=store_path.name + ".", suffix=".tmp", dir=store_path.parent
    )
    try:
        with os.fdopen(handle_fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.write("\n")
        os.replace(temporary_name, store_path)
    except BaseException:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise
    return str(store_path)


def _load_route_delays(
    store_path: Path | None, routes: list[dict[str, Any]]
) -> dict[str, int]:
    if store_path is None or not store_path.is_file():
        return {}
    with store_path.open("r", encoding="utf-8") as handle:
        saved = json.load(handle)
    if not isinstance(saved, dict) or not isinstance(saved.get("routes"), dict):
        raise ValueError(f"路由延迟文件格式无效：{store_path}")
    known_route_ids = {route_id(route) for route in routes}
    delays = {}
    for identifier, latency_ms in saved["routes"].items():
        if identifier not in known_route_ids:
            continue
        if (
            isinstance(latency_ms, bool)
            or not isinstance(latency_ms, int)
            or not 0 <= latency_ms <= MAX_ROUTE_DELAY_MS
        ):
            raise ValueError(f"路由延迟文件包含无效延迟：{identifier}")
        delays[identifier] = latency_ms
    return delays


def _persist_route_delays(
    store_path: Path | None, delays: dict[str, int]
) -> None:
    if store_path is None:
        return
    payload = json.dumps({"routes": delays}, ensure_ascii=False, indent=2)
    store_path.parent.mkdir(parents=True, exist_ok=True)
    handle_fd, temporary_name = tempfile.mkstemp(
        prefix=store_path.name + ".", suffix=".tmp", dir=store_path.parent
    )
    try:
        with os.fdopen(handle_fd, "w", encoding="utf-8") as handle:
            handle.write(payload + "\n")
        os.replace(temporary_name, store_path)
    except BaseException:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


def _import_route(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("导入路由必须是对象")
    method_value = value.get("method")
    if not isinstance(method_value, str) or method_value.lower() not in HTTP_METHODS:
        raise ValueError("导入路由的 HTTP 方法无效")
    method = method_value.upper()
    path = value.get("path")
    if not isinstance(path, str) or not path.startswith("/"):
        raise ValueError("导入路由的路径必须以 / 开头")
    if (
        len(path) > 2048
        or path.startswith("//")
        or any(ord(character) < 0x20 or ord(character) == 0x7F for character in path)
        or "\\" in path
    ):
        raise ValueError("导入路由的路径无效")
    parsed_path = urlsplit(path)
    if parsed_path.path != path or parsed_path.query or parsed_path.fragment:
        raise ValueError("导入路由的路径不能包含查询参数或片段")
    if path == "/" or path == "/_mockdock" or path.startswith("/_mockdock/"):
        raise ValueError("不能导入 Mockdock 管理路径")
    if path == "/__mockdock" or path.startswith("/__mockdock/"):
        raise ValueError("不能导入 Mockdock 管理路径")
    status = value.get("status", 200)
    if isinstance(status, bool) or not isinstance(status, int) or not 100 <= status <= 599:
        raise ValueError("响应状态码必须是 100 到 599 之间的整数")
    request_example = value.get("request_example", {})
    request_examples = value.get("request_examples", {"parameters": []})
    configured_value = value.get("response_example_configured")
    if configured_value is not None and not isinstance(configured_value, bool):
        raise ValueError("response_example_configured 必须是布尔值")
    # Older persisted routes predate this marker, so retain their historical
    # behavior by inferring configuration from the presence of response_example.
    response_example_configured = (
        configured_value if isinstance(configured_value, bool) else "response_example" in value
    )
    response_example = value.get("response_example", {})
    summary = value.get("summary", "")
    if not isinstance(summary, str):
        raise ValueError("接口说明必须是文本")
    if not isinstance(request_examples, dict):
        raise ValueError("请求参数示例必须是 JSON 对象")
    try:
        json.dumps([request_example, request_examples, response_example], ensure_ascii=False)
    except (TypeError, ValueError) as error:
        raise ValueError("请求和响应示例必须是有效 JSON 数据") from error
    return {
        "method": method,
        "path": path,
        "summary": summary,
        "request_example": request_example,
        "request_examples": request_examples,
        "response_example": response_example,
        "response_example_configured": response_example_configured,
        "response_preview": json.dumps(response_example, ensure_ascii=False, separators=(",", ":")),
        "status": status,
        "pattern": _route_pattern(path),
        "operation": {},
        "openapi_imported": True,
    }


def _openapi_import_conflict_key(route: dict[str, Any]) -> tuple[str, str]:
    return route["method"].upper(), _route_pattern(route["path"].rstrip("/")).pattern


def _without_generated_default_variant(
    route: dict[str, Any], variants: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Remove only the runtime fallback that the variant store creates for every route."""
    if route.get("response_example_configured") is not False:
        return variants
    operation = route.get("operation")
    extension = operation.get("x-mockdock-scenarios") if isinstance(operation, dict) else None
    scenarios = extension.get("scenarios") if isinstance(extension, dict) else None
    if isinstance(scenarios, dict) and scenarios:
        return variants
    return [
        variant
        for variant in variants
        if not (
            variant.get("id") == "default"
            and variant.get("name") == "default"
            and variant.get("description") == "默认响应"
            and variant.get("status") == route.get("status")
            and variant.get("headers") == route.get("response_headers", {})
            and variant.get("body") == route.get("response_example", {})
            and variant.get("latency_ms") == 0
            and variant.get("latency_mode") == "fixed"
            and variant.get("latency_min_ms") == 0
            and variant.get("latency_max_ms") == 0
            and variant.get("enabled") is True
            and variant.get("body_type") == route.get("body_type", "json")
        )
    ]


def _load_openapi_import_routes(store_path: Path | None, existing: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if store_path is None or not store_path.exists():
        return []
    with store_path.open("r", encoding="utf-8") as handle:
        saved = json.load(handle)
    entries = saved.get("routes", []) if isinstance(saved, dict) else []
    if not isinstance(entries, list):
        raise ValueError(f"OpenAPI 导入路由保存文件格式错误：{store_path}")
    routes = []
    seen = {_openapi_import_conflict_key(route) for route in existing}
    for entry in entries:
        route = _import_route(entry)
        conflict_key = _openapi_import_conflict_key(route)
        if conflict_key not in seen:
            seen.add(conflict_key)
            routes.append(route)
    return routes


def _persist_openapi_import_routes(store_path: Path | None, routes: list[dict[str, Any]]) -> str:
    if store_path is None:
        return "仅保存在当前进程中"
    fields = (
        "method",
        "path",
        "summary",
        "request_example",
        "request_examples",
        "response_example",
        "response_example_configured",
        "status",
    )
    payload = json.dumps(
        {"routes": [{key: route[key] for key in fields} for route in routes if route.get("openapi_imported")]},
        ensure_ascii=False,
        indent=2,
    )
    store_path.parent.mkdir(parents=True, exist_ok=True)
    handle_fd, temporary_name = tempfile.mkstemp(prefix=store_path.name + ".", suffix=".tmp", dir=store_path.parent)
    try:
        with os.fdopen(handle_fd, "w", encoding="utf-8") as handle:
            handle.write(payload + "\n")
        os.replace(temporary_name, store_path)
    except BaseException:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise
    return str(store_path)


def _validate_curl_route(method_value: Any, path_value: Any) -> tuple[str, str]:
    if not isinstance(method_value, str) or method_value.lower() not in HTTP_METHODS:
        raise ValueError("curl 请求包含不支持的 HTTP 方法")
    method = method_value.upper()
    if not isinstance(path_value, str) or not path_value.startswith("/"):
        raise ValueError("curl 请求路径必须以 / 开头")
    if (
        len(path_value) > 2048
        or path_value.startswith("//")
        or any(ord(character) < 0x20 or ord(character) == 0x7F for character in path_value)
        or "\\" in path_value
    ):
        raise ValueError("curl 请求路径无效")
    parsed = urlsplit(path_value)
    if parsed.path != path_value or parsed.query or parsed.fragment:
        raise ValueError("curl 请求路径不能包含查询参数或片段")
    if path_value == "/" or path_value == "/_mockdock" or path_value.startswith("/_mockdock/"):
        raise ValueError("不能为 Mockdock 管理路径创建 curl 路由")
    if path_value == "/__mockdock" or path_value.startswith("/__mockdock/"):
        raise ValueError("不能为 Mockdock 管理路径创建 curl 路由")
    return method, path_value


def _persist_har_routes(store_path: Path | None, entries: list[dict[str, Any]]) -> str:
    if store_path is None:
        return "仅保存在当前进程中"
    # Only the fields needed to replay a response are saved. Request and response
    # headers are deliberately excluded, including Cookie and authorization data.
    saved_entries = [
        {
            "method": entry["method"],
            "path": entry["path"],
            "query": _query_mapping(entry.get("query")),
            "status": int(entry["status"]),
            "content_type": entry.get("content_type", "application/json"),
            "body_type": entry.get("body_type", "json"),
            "response_body": entry["response_body"],
        }
        for entry in entries
    ]
    payload = json.dumps({"routes": saved_entries}, ensure_ascii=False, indent=2)
    store_path.parent.mkdir(parents=True, exist_ok=True)
    handle_fd, temporary_name = tempfile.mkstemp(
        prefix=store_path.name + ".", suffix=".tmp", dir=store_path.parent
    )
    try:
        with os.fdopen(handle_fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
        os.replace(temporary_name, store_path)
    except BaseException:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise
    return str(store_path)


def _load_sequences(store_path: Path | None) -> list[dict[str, Any]]:
    if store_path is None or not store_path.exists():
        return []
    with store_path.open("r", encoding="utf-8") as handle:
        saved = json.load(handle)
    entries = saved.get("sequences", []) if isinstance(saved, dict) else []
    if not isinstance(entries, list):
        raise ValueError(f"流程保存文件格式错误：{store_path}")
    return [validate_sequence(entry) for entry in entries]


def _persist_sequences(store_path: Path | None, sequences: list[dict[str, Any]]) -> str:
    if store_path is None:
        return "仅保存在当前进程中"
    payload = json.dumps({"sequences": sequences}, ensure_ascii=False, indent=2)
    store_path.parent.mkdir(parents=True, exist_ok=True)
    handle_fd, temporary_name = tempfile.mkstemp(
        prefix=store_path.name + ".", suffix=".tmp", dir=store_path.parent
    )
    try:
        with os.fdopen(handle_fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
        os.replace(temporary_name, store_path)
    except BaseException:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise
    return str(store_path)


def _handler(
    routes: list[dict[str, Any]],
    document: dict[str, Any],
    global_scenario: str | None = None,
    har_store_path: Path | None = None,
    response_variants_path: Path | None = None,
    sequence_store_path: Path | None = None,
    curl_store_path: Path | None = None,
    webhook_capture_path: Path | None = None,
    openapi_import_store_path: Path | None = None,
    acceptance_store_path: Path | None = None,
) -> type[BaseHTTPRequestHandler]:
    global_scenario_state = _GlobalScenarioState(global_scenario)
    saved_sequences = _load_sequences(sequence_store_path)
    sequence_lock = threading.Lock()
    saved_acceptance_cases = (
        load_cases(acceptance_store_path)
        if acceptance_store_path is not None and acceptance_store_path.exists()
        else []
    )
    acceptance_cases_lock = threading.Lock()
    openapi_routes = list(routes)
    har_routes = _load_har_routes(har_store_path)
    imported_routes = _load_openapi_import_routes(openapi_import_store_path, openapi_routes + har_routes)
    known_route_ids = {route_id(route) for route in openapi_routes + har_routes + imported_routes}
    curl_routes = [
        route
        for route in _load_curl_routes(curl_store_path)
        if route_id(route) not in known_route_ids
    ]
    openapi_routes.extend(imported_routes + curl_routes)
    variant_store = ResponseVariantStore(openapi_routes, response_variants_path)
    route_delays_path = (
        response_variants_path.with_suffix(".route-delays.json")
        if response_variants_path is not None
        else None
    )
    route_delays = _load_route_delays(route_delays_path, openapi_routes + har_routes)
    route_delays_lock = threading.RLock()
    rules_path = (
        response_variants_path.with_suffix(".request-response-rules.json")
        if response_variants_path is not None
        else None
    )
    rule_store = RequestMatchingStore(openapi_routes, rules_path)
    template_store = ResponseTemplateStore(
        openapi_routes,
        response_variants_path.with_suffix(".response-templates.json")
        if response_variants_path is not None
        else None,
    )
    stateful_store = StatefulScenarioStore(
        openapi_routes,
        response_variants_path.with_suffix(".stateful-scenarios.json")
        if response_variants_path is not None
        else None,
        response_variants_path.with_suffix(".project-state.json")
        if response_variants_path is not None
        else None,
    )
    collection_store = StatefulCollectionStore(
        response_variants_path.with_suffix(".stateful-collections.json")
        if response_variants_path is not None
        else None
    )
    playback_path = (
        response_variants_path.with_suffix(".ordered-response-playback.json")
        if response_variants_path is not None
        else None
    )
    playback_store = OrderedResponsePlaybackStore(openapi_routes, playback_path)
    webhook_capture = WebhookCaptureStore(webhook_capture_path)
    workbuddy_store = WorkBuddyStore(
        response_variants_path.with_suffix(".workbuddy.json")
        if response_variants_path is not None
        else None
    )
    playback_lock = threading.RLock()
    enabled_variants_by_route = {
        item["id"]: {variant["id"] for variant in item["variants"] if variant["enabled"]}
        for item in variant_store.list_routes(openapi_routes)
    }
    for playback_route in playback_store.list_routes():
        if playback_route["configured"] and any(
            step["variant_id"] not in enabled_variants_by_route[playback_route["id"]]
            for step in playback_route["steps"]
        ):
            raise ValueError(
                f"顺序播放配置引用了不存在或已停用的响应变体：{playback_route['id']}"
            )
    request_log: list[dict[str, Any]] = []
    request_log_lock = threading.Lock()
    request_rule_capture_lock = threading.Lock()
    request_log_next_id = 1
    pending_replay_tokens: dict[str, int | None] = {}
    saved_har_entries: list[dict[str, Any]] = []
    for route in har_routes:
        saved_har_entries.append(
            {
                "method": route["method"],
                "path": route["path"],
                "query": route["query_params"],
                "status": route["status"],
                "content_type": route["content_type"],
                "body_type": route["body_type"],
                "response_body": route["response_example"],
            }
        )
    routes[:] = openapi_routes + har_routes
    har_lock = threading.Lock()
    curl_lock = threading.Lock()
    openapi_import_lock = threading.Lock()

    def _playback_references_variant(identifier: str, variant_id: str) -> bool:
        state = playback_store.get(identifier)
        return state["configured"] and any(
            step["variant_id"] == variant_id for step in state["steps"]
        )

    class MockHandler(BaseHTTPRequestHandler):
        server_version = "Mockdock/0.1.0"

        def log_message(self, format: str, *args: Any) -> None:
            safe_args = list(args)
            if safe_args and isinstance(safe_args[0], str):
                request_line = safe_args[0].split(" ", 2)
                if len(request_line) == 3:
                    parsed_target = urlsplit(request_line[1])
                    path = parsed_target.path
                    if path.startswith("/__mockdock/webhook/"):
                        path = "/__mockdock/webhook"
                    query_pairs = parse_qsl(parsed_target.query, keep_blank_values=True)
                    if any(_is_sensitive_example_name(name) for name, _ in query_pairs):
                        query = urlencode(
                            [
                                (
                                    name,
                                    REDACTED_VALUE
                                    if _is_sensitive_example_name(name)
                                    else value,
                                )
                                for name, value in query_pairs
                            ]
                        )
                    else:
                        query = parsed_target.query
                    target = path + ("?" + query if query else "")
                    safe_args[0] = " ".join((request_line[0], target, request_line[2]))
            print("[mockdock] " + format % tuple(safe_args))

        def _send_json(
            self,
            value: Any,
            status: int = 200,
            headers: dict[str, str] | None = None,
        ) -> None:
            self.send_response(status)
            no_body = status in {204, 205, 304}
            payload = b"" if no_body else _json_bytes(value)
            response_headers = {"content-type": ("Content-Type", "application/json; charset=utf-8")}
            for name, header_value in (headers or {}).items():
                lowered = str(name).lower()
                if lowered not in {"content-length", "connection", "transfer-encoding"}:
                    response_headers[lowered] = (str(name), str(header_value))
            if not no_body:
                response_headers["content-length"] = ("Content-Length", str(len(payload)))
            for name, header_value in response_headers.values():
                self.send_header(name, header_value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(payload)

        def _send_mock_response(
            self,
            value: Any,
            status: int,
            headers: dict[str, str] | None = None,
            body_type: str = "json",
        ) -> None:
            self.send_response(status)
            no_body = status in {204, 205, 304}
            payload = (
                b""
                if no_body
                else value.encode("utf-8")
                if body_type == "text"
                else _json_bytes(value)
            )
            content_type = (
                "text/plain; charset=utf-8"
                if body_type == "text"
                else "application/json; charset=utf-8"
            )
            response_headers = {"content-type": ("Content-Type", content_type)}
            for name, header_value in (headers or {}).items():
                lowered = str(name).lower()
                if lowered not in {"content-length", "connection", "transfer-encoding"}:
                    response_headers[lowered] = (str(name), str(header_value))
            if not no_body:
                response_headers["content-length"] = ("Content-Length", str(len(payload)))
            for name, header_value in response_headers.values():
                self.send_header(name, header_value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(payload)

        def _matching_route(
            self,
            method: str,
            path: str,
            query: dict[str, list[str]] | None = None,
        ) -> dict[str, Any] | None:
            request_query = query or {}
            path_matches = [
                route
                for route in routes
                if route["method"] == method and route["pattern"].fullmatch(path)
            ]
            har_matches = [route for route in path_matches if route.get("har_imported")]
            matches = (
                [route for route in har_matches if route.get("query_params", {}) == request_query]
                if har_matches
                else path_matches
            )
            if not matches:
                return None
            return max(
                matches,
                key=lambda route: (
                    bool(route.get("har_imported")),
                    sum(
                        not (part.startswith("{") and part.endswith("}"))
                        for part in route["path"].strip("/").split("/")
                    ),
                ),
            )

        def _read_json(self) -> Any:
            size = int(self.headers.get("Content-Length", "0") or 0)
            body = self.rfile.read(size) if size else b"{}"
            return json.loads(body)

        def _record_workbuddy_replay(
            self,
            method: str,
            path: str,
            query: dict[str, list[str]],
            request_body: dict[str, Any],
            scenario: str,
            status: int,
            response_body: dict[str, Any],
        ) -> None:
            replay = {
                "id": response_body.get("id", f"workbuddy-{time.time_ns()}"),
                "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                "method": method,
                "path": path,
                "url": self.path,
                "query": query,
                "headers": dict(self.headers.items()),
                "body": request_body,
                "scenario": scenario,
                "model": response_body.get("model", request_body.get("model")),
                "status": status,
                "response": response_body,
            }
            if scenario == "timeout":
                replay.update({"degraded": True, "fallback": True})
            workbuddy_store.record(replay)

        def _stateful_collections_api(
            self, path: str, method: str, query: dict[str, list[str]]
        ) -> bool:
            api_path = "/_mockdock/stateful-collections"
            normalized_path = path.rstrip("/") or "/"
            if normalized_path != api_path and not normalized_path.startswith(api_path + "/"):
                return False

            suffix = normalized_path[len(api_path):].strip("/")
            if not suffix:
                if method == "GET":
                    self._send_json({"collections": collection_store.list_collections()})
                    return True
                if method != "POST":
                    self._send_json({"error": "请求方法不受支持"}, 405)
                    return True
                try:
                    payload = self._read_json()
                    if not isinstance(payload, dict):
                        raise ValueError("请求内容必须是 JSON 对象")
                    collection = collection_store.create(
                        payload.get("name"),
                        payload.get("base_path"),
                        payload.get("id_field", "id"),
                        payload.get("records", []),
                    )
                except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
                    self._send_json({"error": str(error) or "请求内容必须是有效 JSON"}, 400)
                    return True
                except OSError as error:
                    self._send_json({"error": f"无法保存集合：{error}"}, 500)
                    return True
                self._send_json(collection, 201)
                return True

            parts = suffix.split("/")
            collection_id = unquote(parts[0])
            try:
                if len(parts) == 2 and parts[1] == "records" and method == "GET":
                    filters = {
                        name: values
                        for name, values in query.items()
                        if not name.startswith("__")
                    }
                    records = collection_store.list_records(collection_id, filters)
                    self._send_json({"records": records})
                    return True
                if len(parts) == 2 and parts[1] == "reset" and method == "POST":
                    self._send_json(collection_store.reset(collection_id))
                    return True
                if len(parts) != 1:
                    self._send_json({"error": "未找到临时数据集合接口"}, 404)
                    return True

                if method == "GET":
                    self._send_json(collection_store.get(collection_id))
                    return True
                if method == "PUT":
                    payload = self._read_json()
                    if not isinstance(payload, dict):
                        raise ValueError("请求内容必须是 JSON 对象")
                    if "records" in payload and not isinstance(payload["records"], list):
                        raise ValueError("记录必须是 JSON 数组")
                    collection = collection_store.update(
                        collection_id,
                        name=payload.get("name"),
                        base_path=payload.get("base_path"),
                        id_field=payload.get("id_field"),
                        records=payload.get("records"),
                    )
                    self._send_json(collection)
                    return True
                if method == "DELETE":
                    collection_store.delete(collection_id)
                    self._send_json({"deleted": True})
                    return True
                self._send_json({"error": "请求方法不受支持"}, 405)
                return True
            except KeyError:
                self._send_json({"error": "未找到临时数据集合"}, 404)
            except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
                self._send_json({"error": str(error) or "请求内容必须是有效 JSON"}, 400)
            except OSError as error:
                self._send_json({"error": f"无法保存集合：{error}"}, 500)
            return True

        def _stateful_collection_route(
            self, method: str, path: str, query: dict[str, list[str]]
        ) -> bool:
            normalized_path = path.rstrip("/") or "/"
            collections = sorted(
                collection_store.list_collections(),
                key=lambda item: len(item["base_path"]),
                reverse=True,
            )
            for collection in collections:
                base_path = collection["base_path"]
                collection_id = collection["id"]
                if normalized_path == base_path:
                    if method == "GET":
                        filters = {
                            name: values
                            for name, values in query.items()
                            if not name.startswith("__")
                        }
                        self._send_json(collection_store.list_records(collection_id, filters))
                        return True
                    if method == "POST":
                        try:
                            record = self._read_json()
                            if not isinstance(record, dict):
                                raise ValueError("请求内容必须是 JSON 对象")
                            created = collection_store.create_record(collection_id, record)
                        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
                            self._send_json({"error": str(error) or "请求内容必须是有效 JSON"}, 400)
                            return True
                        self._send_json(created, 201)
                        return True
                    self._send_json({"error": "请求方法不受支持", "allowed": ["GET", "POST"]}, 405)
                    return True

                record_prefix = base_path + "/"
                if not normalized_path.startswith(record_prefix):
                    continue
                encoded_id = normalized_path[len(record_prefix):]
                if not encoded_id or "/" in encoded_id:
                    continue
                record_id = unquote(encoded_id)
                try:
                    if method == "GET":
                        self._send_json(collection_store.get_record(collection_id, record_id))
                    elif method in {"PUT", "PATCH"}:
                        payload = self._read_json()
                        if not isinstance(payload, dict):
                            raise ValueError("请求内容必须是 JSON 对象")
                        updated = collection_store.update_record(
                            collection_id, record_id, payload, replace=method == "PUT"
                        )
                        self._send_json(updated)
                    elif method == "DELETE":
                        deleted = collection_store.delete_record(collection_id, record_id)
                        self._send_json(deleted)
                    else:
                        self._send_json(
                            {"error": "请求方法不受支持", "allowed": ["GET", "PUT", "PATCH", "DELETE"]},
                            405,
                        )
                    return True
                except KeyError:
                    self._send_json({"error": "未找到集合记录"}, 404)
                    return True
                except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
                    self._send_json({"error": str(error) or "请求内容必须是有效 JSON"}, 400)
                    return True
            return False

        def _acceptance_cases_api(self, path: str, method: str) -> bool:
            if path == "/_mockdock/acceptance-cases/run":
                if method != "POST":
                    self._send_json({"error": "请求方法不受支持"}, 405)
                    return True
                with acceptance_cases_lock:
                    cases = list(saved_acceptance_cases)
                try:
                    report = run_cases(self._sequence_base_url(), cases)
                except (TypeError, ValueError) as error:
                    self._send_json({"error": str(error)}, 400)
                    return True
                self._send_json(report)
                return True

            if path != "/_mockdock/acceptance-cases":
                return False
            if method == "GET":
                with acceptance_cases_lock:
                    cases = list(saved_acceptance_cases)
                self._send_json({"cases": cases})
                return True
            if method != "PUT":
                self._send_json({"error": "请求方法不受支持"}, 405)
                return True
            try:
                payload = self._read_json()
                if not isinstance(payload, dict) or not isinstance(payload.get("cases"), list):
                    raise ValueError("cases 必须是 JSON 数组")
                if acceptance_store_path is not None:
                    cases = save_cases(acceptance_store_path, payload["cases"])
                else:
                    cases = validate_cases(payload["cases"])
            except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
                self._send_json({"error": str(error) or "请求内容必须是有效 JSON"}, 400)
                return True
            except OSError as error:
                self._send_json({"error": f"无法保存验收用例：{error}"}, 500)
                return True
            with acceptance_cases_lock:
                saved_acceptance_cases[:] = cases
            self._send_json({"cases": cases})
            return True

        def _sequence_base_url(self) -> str:
            address, port = self.server.server_address[:2]
            if address in {"", "0.0.0.0"}:
                address = "127.0.0.1"
            elif address == "::":
                address = "::1"
            if ":" in address and not address.startswith("["):
                address = f"[{address}]"
            return f"http://{address}:{port}"

        def _run_sequence(self, value: Any) -> None:
            try:
                sequence = validate_sequence(value)
            except (TypeError, ValueError) as error:
                self._send_json({"error": str(error)}, 400)
                return

            results: dict[str, dict[str, Any]] = {}
            completed = []
            base_url = self._sequence_base_url()
            for configured_step in sequence["steps"]:
                request_info = None
                try:
                    step = interpolate(configured_step, results)
                    headers = {str(key): str(item) for key, item in step["headers"].items()}
                    if step["scenario"]:
                        headers["X-Mockdock-Scenario"] = step["scenario"]
                    path = step["path"]
                    if path.startswith(("/_mockdock/", "/__mockdock/")):
                        raise ValueError("流程步骤不能调用 Mockdock 管理接口")
                    if step["query"]:
                        query = urlencode(step["query"], doseq=True)
                        path += ("&" if "?" in path else "?") + query
                    body = None
                    if step["body"] is not None:
                        body = json.dumps(step["body"], ensure_ascii=False).encode("utf-8")
                        if not any(name.lower() == "content-type" for name in headers):
                            headers["Content-Type"] = "application/json"
                    request_info = {
                        "method": step["method"],
                        "path": path,
                        "headers": headers,
                        "body": step["body"],
                    }
                    request = Request(
                        base_url + path,
                        data=body,
                        headers=headers,
                        method=step["method"],
                    )
                    try:
                        response = urlopen(request, timeout=10)
                    except HTTPError as error:
                        response = error
                    with response:
                        response_body = response.read()
                        try:
                            decoded_body = json.loads(response_body) if response_body else None
                        except (UnicodeDecodeError, json.JSONDecodeError):
                            decoded_body = response_body.decode("utf-8", errors="replace")
                        response_info = {
                            "status": response.status,
                            "headers": dict(response.headers.items()),
                            "body": decoded_body,
                        }
                    results[step["id"]] = response_info
                    completed.append(
                        {
                            "id": step["id"],
                            "name": step["name"],
                            "step": {"id": step["id"], "name": step["name"]},
                            "request": request_info,
                            "response": response_info,
                            "status": response_info["status"],
                        }
                    )
                except (TypeError, ValueError, URLError, OSError) as error:
                    completed.append(
                        {
                            "id": configured_step["id"],
                            "name": configured_step["name"],
                            "step": {"id": configured_step["id"], "name": configured_step["name"]},
                            "request": request_info,
                            "response": None,
                            "status": None,
                            "error": str(error),
                        }
                    )
                    break
            self._send_json({"name": sequence["name"], "steps": completed})

        def _response(
            self,
            route: dict[str, Any],
            selected: str | None = None,
            selected_variant: str | None = None,
            request_query: dict[str, list[str]] | None = None,
            request_body: Any = None,
            ordered_variant: str | None = None,
            request_headers: dict[str, Any] | None = None,
            *,
            request_method: str,
        ) -> dict[str, Any]:
            if route.get("har_imported"):
                return {
                    "status": route["status"],
                    "headers": route["response_headers"],
                    "body": route["response_example"],
                    "body_type": route["body_type"],
                }
            identifier = route_id(route)
            parsed = urlsplit(self.path)
            query = (
                request_query
                if request_query is not None
                else parse_qs(parsed.query, keep_blank_values=True)
            )
            query_variant = next(iter(query.get("__mockdock_variant", [])), None)
            if query_variant is None:
                query_variant = next(iter(query.get("__variant", [])), None)
            headers = {
                str(name).lower(): value
                for name, value in (
                    request_headers if request_headers is not None else self.headers
                ).items()
            }
            explicit_variant = selected_variant or headers.get("x-mockdock-variant")
            selected = selected or headers.get("x-mockdock-scenario") or next(
                iter(query.get("__scenario", [])), None
            )
            if explicit_variant or query_variant:
                response = variant_store.response(
                    identifier, explicit_variant, query_variant
                )
                if response["id"] in {explicit_variant, query_variant}:
                    response["match_source"] = "explicit"
                    return response
            if selected is not None:
                response = variant_store.response(identifier, selected)
                if response["id"] == selected:
                    response["match_source"] = "explicit"
                    return response
            if ordered_variant is not None:
                response = variant_store.response(identifier, ordered_variant)
                response["match_source"] = "sequence"
                return response
            matched_rule = rule_store.match(
                identifier,
                query,
                headers,
                request_body,
                method=request_method,
            )
            if matched_rule is not None:
                response = variant_store.response(
                    identifier, matched_rule["response_variant_id"]
                )
                response["matched_rule"] = matched_rule
                response["match_source"] = "rule"
                return response
            if rule_store.has_rules(identifier):
                # Once rules are configured, their selected default must be stable
                # for unmatched requests instead of being overridden by the UI's
                # automatically attached OpenAPI scenario selection.
                response = variant_store.response(identifier)
                response["match_source"] = "default"
                return response
            response = variant_store.response(
                identifier,
                explicit_variant,
                query_variant,
                selected,
                global_scenario_state.get(),
            )
            response["match_source"] = "default"
            return response

        def _global_scenario_api(self, path: str, method: str) -> bool:
            if path != "/_mockdock/scenario":
                return False
            if method == "GET":
                self._send_json(
                    {
                        "scenario": global_scenario_state.get(),
                        "scenarios": variant_store.list_scenarios(),
                    }
                )
                return True
            if method != "PUT":
                self._send_json({"error": "请求方法不受支持"}, 405)
                return True
            try:
                payload = self._read_json()
            except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                return True
            if not isinstance(payload, dict):
                self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                return True
            if "scenario" not in payload:
                self._send_json({"error": "scenario 字段不能为空"}, 400)
                return True
            scenario = payload["scenario"]
            if scenario is not None and not isinstance(scenario, str):
                self._send_json({"error": "scenario 必须是字符串或 null"}, 400)
                return True
            scenarios = variant_store.list_scenarios()
            if isinstance(scenario, str):
                if not scenario.strip():
                    self._send_json({"error": "scenario 不能为空，请使用 null 清除全局场景"}, 400)
                    return True
                available = {item["id"] for item in scenarios}
                if scenario not in available:
                    scenario = scenario.strip()
                if scenario not in available:
                    self._send_json({"error": f"场景不存在或未启用：{scenario}"}, 400)
                    return True
            self._send_json(
                {
                    "scenario": global_scenario_state.set(scenario),
                    "scenarios": scenarios,
                }
            )
            return True

        def _apply_response_template(
            self,
            route: dict[str, Any],
            response: dict[str, Any],
            request_path: str,
            request_query: dict[str, list[str]],
            request_body: Any,
        ) -> dict[str, Any]:
            if route.get("har_imported"):
                return response
            template = template_store.get(route_id(route))
            if template["configured"]:
                response["body"] = render_template(
                    template["template"],
                    _route_path_params(route, request_path),
                    request_query,
                    request_body,
                    preserve_types=template["body_type"] == "json",
                )
                response["body_type"] = template["body_type"]
            return response

        def _ordered_response_playback_api(self, path: str, method: str) -> bool:
            base_path = "/_mockdock/ordered-response-playback"
            reset_path = base_path + "/reset"
            if path not in {base_path, reset_path}:
                return False
            if method == "GET" and path == base_path:
                with playback_lock:
                    variants = variant_store.list_routes(openapi_routes)
                    for route in variants:
                        route.update(playback_store.get(route["id"]))
                self._send_json({"routes": variants})
                return True
            if (method, path) not in {
                ("PUT", base_path),
                ("DELETE", base_path),
                ("POST", reset_path),
            }:
                self._send_json({"error": "请求方法不受支持"}, 405)
                return True
            try:
                payload = self._read_json()
            except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                return True
            if not isinstance(payload, dict):
                self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                return True
            identifier = payload.get("route_id")
            if not isinstance(identifier, str) or not identifier.strip():
                self._send_json({"error": "route_id 必须是非空字符串"}, 400)
                return True
            try:
                with playback_lock:
                    if method == "PUT":
                        route = next(
                            item
                            for item in variant_store.list_routes(openapi_routes)
                            if item["id"] == identifier
                        )
                        enabled_variants = {
                            variant["id"]
                            for variant in route["variants"]
                            if variant["enabled"]
                        }
                        steps = payload.get("steps")
                        if not isinstance(steps, list):
                            self._send_json({"error": "steps 必须是播放步骤数组"}, 400)
                            return True
                        for index, step in enumerate(steps, start=1):
                            variant_id = step.get("variant_id") if isinstance(step, dict) else None
                            if not isinstance(variant_id, str) or variant_id not in enabled_variants:
                                self._send_json(
                                    {"error": f"第 {index} 步必须选择此接口已启用的响应变体"},
                                    400,
                                )
                                return True
                        state = playback_store.configure(
                            identifier, steps, payload.get("mode", "hold")
                        )
                    elif method == "POST":
                        state = playback_store.reset(identifier)
                    else:
                        state = playback_store.clear(identifier)
            except StopIteration:
                self._send_json({"error": f"未找到路由：{identifier}"}, 404)
                return True
            except KeyError as error:
                self._send_json({"error": str(error).strip("'")}, 404)
                return True
            except ValueError as error:
                self._send_json({"error": str(error)}, 400)
                return True
            except OSError as error:
                self._send_json({"error": f"无法保存顺序播放配置：{error}"}, 500)
                return True
            self._send_json(state)
            return True

        def _response_templates_api(self, path: str, method: str) -> bool:
            base_path = "/_mockdock/response-templates"
            if path != base_path:
                return False
            if method == "GET":
                self._send_json({"routes": template_store.list_routes(openapi_routes)})
                return True
            if method not in {"PUT", "DELETE"}:
                self._send_json({"error": "请求方法不受支持"}, 405)
                return True
            try:
                payload = self._read_json()
            except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                return True
            if not isinstance(payload, dict):
                self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                return True
            identifier = payload.get("route_id")
            if not isinstance(identifier, str) or not identifier.strip():
                self._send_json({"error": "route_id 必须是非空字符串"}, 400)
                return True
            identifier = identifier.strip()
            if method == "PUT" and "template" not in payload:
                self._send_json({"error": "template 字段不能为空"}, 400)
                return True
            try:
                config = (
                    template_store.replace(
                        identifier, payload["template"], payload.get("body_type", "json")
                    )
                    if method == "PUT"
                    else template_store.clear(identifier)
                )
            except KeyError:
                self._send_json({"error": f"未找到路由：{identifier}"}, 404)
                return True
            except ValueError as error:
                self._send_json({"error": str(error)}, 400)
                return True
            except OSError as error:
                self._send_json({"error": f"无法保存响应模板：{error}"}, 500)
                return True
            self._send_json({"route_id": identifier, **config})
            return True

        def _route_delays_api(self, path: str, method: str) -> bool:
            base_path = "/_mockdock/route-delays"
            if path != base_path:
                return False
            if method == "GET":
                with route_delays_lock:
                    listed_routes = [
                        {
                            "id": route_id(route),
                            "method": route["method"],
                            "path": route["path"],
                            "summary": route.get("summary"),
                            "configured": route_id(route) in route_delays,
                            "latency_ms": route_delays.get(route_id(route), 0),
                        }
                        for route in routes
                    ]
                self._send_json({"routes": listed_routes})
                return True
            if method not in {"POST", "DELETE"}:
                self._send_json({"error": "请求方法不受支持"}, 405)
                return True
            try:
                payload = self._read_json()
            except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                return True
            if not isinstance(payload, dict):
                self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                return True
            identifier = payload.get("route_id")
            if not isinstance(identifier, str) or not identifier.strip():
                self._send_json({"error": "route_id 必须是非空字符串"}, 400)
                return True
            identifier = identifier.strip()
            matching_route = next(
                (route for route in routes if route_id(route) == identifier), None
            )
            if matching_route is None:
                self._send_json({"error": f"未找到路由：{identifier}"}, 404)
                return True
            if method == "POST":
                latency_ms = payload.get("latency_ms")
                if isinstance(latency_ms, bool) or not isinstance(latency_ms, int):
                    self._send_json({"error": "latency_ms 必须是整数"}, 400)
                    return True
                if latency_ms < 0:
                    self._send_json({"error": "latency_ms 不能小于 0"}, 400)
                    return True
                if latency_ms > MAX_ROUTE_DELAY_MS:
                    self._send_json(
                        {"error": f"latency_ms 不能超过 {MAX_ROUTE_DELAY_MS} 毫秒"},
                        400,
                    )
                    return True
            with route_delays_lock:
                updated_delays = dict(route_delays)
                if method == "POST":
                    updated_delays[identifier] = latency_ms
                else:
                    updated_delays.pop(identifier, None)
                try:
                    _persist_route_delays(route_delays_path, updated_delays)
                except OSError as error:
                    self._send_json({"error": f"无法保存路由延迟配置：{error}"}, 500)
                    return True
                route_delays.clear()
                route_delays.update(updated_delays)
            self._send_json(
                {"route_id": identifier, "latency_ms": latency_ms}
                if method == "POST"
                else {"route_id": identifier, "latency_ms": 0, "deleted": True}
            )
            return True

        def _request_response_rules_api(self, path: str, method: str) -> bool:
            base_path = "/_mockdock/request-response-rules"
            if path != base_path:
                return False
            if method == "GET":
                variants = {
                    item["id"]: item
                    for item in variant_store.list_routes(openapi_routes)
                }
                route_rules = rule_store.list_routes(openapi_routes)
                for route in route_rules:
                    response_route = variants.get(route["id"], {})
                    route["selected"] = response_route.get("selected")
                    route["variants"] = response_route.get("variants", [])
                self._send_json({"routes": route_rules})
                return True
            if method != "PUT":
                self._send_json({"error": "请求方法不受支持"}, 405)
                return True
            try:
                payload = self._read_json()
            except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                return True
            if not isinstance(payload, dict):
                self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                return True
            identifier = payload.get("route_id")
            rules = payload.get("rules")
            default_response_id = payload.get("default_response_id")
            if not isinstance(identifier, str) or not identifier:
                self._send_json({"error": "route_id 必须是非空字符串"}, 400)
                return True
            try:
                existing_route = next(
                    route for route in variant_store.list_routes(openapi_routes)
                    if route["id"] == identifier
                )
            except StopIteration:
                self._send_json({"error": f"未找到路由：{identifier}"}, 404)
                return True
            valid_variants = {
                variant["id"] for variant in existing_route["variants"]
                if variant["enabled"]
            }
            if not isinstance(default_response_id, str) or default_response_id not in valid_variants:
                self._send_json({"error": "默认响应必须选择此接口已启用的响应场景"}, 400)
                return True
            if not isinstance(rules, list):
                self._send_json({"error": "rules 必须是有序规则数组"}, 400)
                return True
            for rule in rules:
                variant_id = rule.get("response_variant_id") if isinstance(rule, dict) else None
                if not isinstance(variant_id, str) or variant_id not in valid_variants:
                    self._send_json({"error": "每条规则都必须选择此接口已启用的响应场景"}, 400)
                    return True
            old_default = existing_route["selected"]
            try:
                variant_store.select(identifier, default_response_id)
                normalized_rules = rule_store.replace(identifier, rules)
            except KeyError as error:
                self._send_json({"error": str(error).strip("'")}, 404)
            except ValueError as error:
                try:
                    if old_default:
                        variant_store.select(identifier, old_default)
                except (KeyError, OSError, ValueError):
                    pass
                self._send_json({"error": str(error)}, 400)
            except OSError as error:
                try:
                    if old_default:
                        variant_store.select(identifier, old_default)
                except (KeyError, OSError, ValueError):
                    pass
                self._send_json({"error": f"无法保存请求响应规则：{error}"}, 500)
            else:
                self._send_json(
                    {
                        "route_id": identifier,
                        "rules": normalized_rules,
                        "default_response_id": default_response_id,
                    }
                )
            return True

        def _stateful_scenarios_api(self, path: str, method: str) -> bool:
            routes_path = "/_mockdock/stateful-scenarios"
            state_path = "/_mockdock/state"
            reset_path = state_path + "/reset"
            if path not in {routes_path, state_path, reset_path}:
                return False

            if path == routes_path and method == "GET":
                self._send_json({"routes": stateful_store.list_routes()})
                return True
            if path == state_path and method == "GET":
                self._send_json({"values": stateful_store.values()})
                return True
            if path == reset_path and method == "POST":
                try:
                    values = stateful_store.reset()
                except OSError as error:
                    self._send_json({"error": f"无法重置项目状态：{error}"}, 500)
                    return True
                self._send_json({"values": values})
                return True
            if (path, method) not in {
                (routes_path, "PUT"),
                (state_path, "PUT"),
            }:
                self._send_json({"error": "请求方法不受支持"}, 405)
                return True

            try:
                payload = self._read_json()
            except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                return True
            if not isinstance(payload, dict):
                self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                return True

            if path == state_path:
                try:
                    values = stateful_store.replace_values(payload.get("values"))
                except ValueError as error:
                    self._send_json({"error": str(error)}, 400)
                    return True
                except OSError as error:
                    self._send_json({"error": f"无法保存项目状态：{error}"}, 500)
                    return True
                self._send_json({"values": values})
                return True

            identifier = payload.get("route_id")
            if not isinstance(identifier, str) or not identifier.strip():
                self._send_json({"error": "route_id 必须是非空字符串"}, 400)
                return True
            try:
                config = stateful_store.replace_config(
                    identifier.strip(), payload.get("writes", []), payload.get("reads", [])
                )
            except KeyError:
                self._send_json({"error": f"未找到路由：{identifier.strip()}"}, 404)
                return True
            except ValueError as error:
                self._send_json({"error": str(error)}, 400)
                return True
            except OSError as error:
                self._send_json({"error": f"无法保存状态规则：{error}"}, 500)
                return True
            self._send_json({"route_id": identifier.strip(), **config})
            return True

        def _response_variants_api(self, path: str, method: str) -> bool:
            base_path = "/_mockdock/response-variants"
            if path not in {base_path, base_path + "/selected"}:
                return False
            if path == base_path and method == "GET":
                self._send_json({"routes": variant_store.list_routes(openapi_routes)})
                return True
            allowed = {"POST", "PATCH", "DELETE"} if path == base_path else {"PUT"}
            if method not in allowed:
                self._send_json({"error": "请求方法不受支持"}, 405)
                return True
            try:
                payload = self._read_json()
            except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                return True
            if not isinstance(payload, dict):
                self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                return True
            identifier = payload.get("route_id")
            if not isinstance(identifier, str) or not identifier:
                self._send_json({"error": "route_id 必须是非空字符串"}, 400)
                return True
            try:
                if method == "POST" and path == base_path:
                    result = variant_store.create(identifier, payload.get("variant"))
                    self._send_json({"variant": result}, 201)
                elif method == "PUT" and path == base_path + "/selected":
                    result = variant_store.select(identifier, payload.get("variant_id"))
                    self._send_json({"variant": result})
                elif method == "PATCH" and path == base_path:
                    variant_id = payload.get("variant_id")
                    changes = payload.get("variant")
                    route_rules = next(
                        (
                            item
                            for item in rule_store.list_routes(openapi_routes)
                            if item["id"] == identifier
                        ),
                        None,
                    )
                    with playback_lock:
                        if (
                            isinstance(changes, dict)
                            and changes.get("enabled") is False
                            and _playback_references_variant(identifier, variant_id)
                        ):
                            self._send_json(
                                {"error": "此响应变体仍被顺序播放引用，请先修改播放序列"}, 409
                            )
                            return True
                        if (
                            isinstance(changes, dict)
                            and changes.get("enabled") is False
                            and route_rules
                            and any(
                                rule["response_variant_id"] == variant_id
                                for rule in route_rules["rules"]
                            )
                        ):
                            self._send_json(
                                {"error": "此响应场景仍被请求规则引用，请先修改规则"}, 409
                            )
                            return True
                        result = variant_store.update(
                            identifier,
                            variant_id,
                            changes,
                        )
                    self._send_json({"variant": result})
                elif method == "DELETE" and path == base_path:
                    variant_id = payload.get("variant_id")
                    route_rules = next(
                        (
                            item
                            for item in rule_store.list_routes(openapi_routes)
                            if item["id"] == identifier
                        ),
                        None,
                    )
                    with playback_lock:
                        if _playback_references_variant(identifier, variant_id):
                            self._send_json(
                                {"error": "此响应变体仍被顺序播放引用，请先修改播放序列"}, 409
                            )
                            return True
                        if route_rules and any(
                            rule["response_variant_id"] == variant_id
                            for rule in route_rules["rules"]
                        ):
                            self._send_json(
                                {"error": "此响应变体仍被请求规则引用，请先修改规则"}, 409
                            )
                            return True
                        variant_store.delete(identifier, variant_id)
                    self._send_json({"deleted": variant_id})
                else:
                    self._send_json({"error": "未找到响应变体管理接口"}, 404)
            except KeyError as error:
                self._send_json({"error": str(error).strip("'")}, 404)
            except VariantConflictError as error:
                self._send_json({"error": str(error)}, 409)
            except ValueError as error:
                self._send_json({"error": str(error)}, 400)
            except OSError as error:
                self._send_json({"error": f"无法保存响应变体：{error}"}, 500)
            return True

        def _request_body(self) -> Any:
            size = int(self.headers.get("Content-Length", "0") or 0)
            raw = self.rfile.read(size) if size else b""
            if len(raw) != size:
                self._request_log_body = {
                    "body": None,
                    "body_replayable": False,
                    "body_replay_reason": "请求体未完整接收，无法安全重放",
                }
            elif self.headers.get("Content-Encoding", "identity").lower() not in {"", "identity"}:
                self._request_log_body = {
                    "body": None,
                    "body_replayable": False,
                    "body_replay_reason": "经过压缩或编码的请求体无法安全重放",
                }
            else:
                self._request_log_body = _request_log_body_capture(
                    raw, self.headers.get("Content-Type", "")
                )
            if not raw:
                return None
            try:
                return json.loads(raw)
            except (json.JSONDecodeError, UnicodeDecodeError):
                return raw.decode("utf-8", errors="replace")

        def _record_request(
            self,
            method: str,
            path: str,
            route: dict[str, Any],
            query: dict[str, list[str]],
            body: Any,
            status: int | None = None,
        ) -> int:
            nonlocal request_log_next_id
            with request_log_lock:
                logged_request_id = request_log_next_id
                request_headers = {
                    name: value
                    for name, value in self.headers.items()
                    if name.lower() != "x-mockdock-replay-token"
                }
                body_capture = getattr(
                    self,
                    "_request_log_body",
                    {
                        "body": None,
                        "body_replayable": False,
                        "body_replay_reason": "无法读取请求体重放信息",
                    },
                )
                body_type = body_capture.get("body_type")
                if body_type not in {"json", "text", "none"}:
                    content_type = self.headers.get("Content-Type", "")
                    media_type = content_type.split(";", 1)[0].strip().lower()
                    if body is None:
                        body_type = "none"
                    elif (
                        isinstance(body, (dict, list, bool, int, float))
                        or media_type == "application/json"
                        or media_type.endswith("+json")
                    ):
                        body_type = "json"
                    else:
                        body_type = "text"
                entry = {
                    "id": logged_request_id,
                    "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                    "method": method,
                    "path": path,
                    "route": route["path"],
                    "query": _redact_curl_example(query),
                    "headers": _redact_curl_example(request_headers),
                    "body_type": body_type,
                    **body_capture,
                }
                if status is not None:
                    entry["status"] = status
                request_log.append(entry)
                request_log_next_id += 1
                if len(request_log) > REQUEST_LOG_LIMIT:
                    del request_log[:-REQUEST_LOG_LIMIT]
                replay_token = getattr(self, "_mockdock_replay_token", None)
                if replay_token in pending_replay_tokens:
                    pending_replay_tokens[replay_token] = logged_request_id
            return logged_request_id

        def _webhook_api(self, path: str, method: str) -> bool:
            if path == "/_mockdock/webhook/playground/config":
                if method == "GET":
                    self._send_json(playground.playground_config())
                elif method == "POST":
                    payload = self._request_body() or {}
                    if not isinstance(payload, dict):
                        self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                        return True
                    try:
                        self._send_json(
                            playground.configure_playground(payload.get("url", ""))
                        )
                    except ValueError as error:
                        self._send_json({"error": str(error)}, 400)
                else:
                    self._send_json({"error": "请求方法不受支持"}, 405)
                return True

            if path == "/_mockdock/webhook/playground/events":
                if method == "GET":
                    self._send_json({"events": playground.playground_events()})
                    return True
                if method == "POST":
                    payload = self._request_body()
                    if not isinstance(payload, dict):
                        self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                        return True
                    try:
                        event = playground.send_playground_event(
                            payload.get("event_name"),
                            payload.get("headers", {}),
                            payload.get("payload"),
                        )
                    except ValueError as error:
                        self._send_json({"error": str(error)}, 400)
                    else:
                        self._send_json(event)
                    return True

            prefix = "/_mockdock/webhook/playground/events/"
            if path.startswith(prefix):
                suffix = path[len(prefix):]
                if suffix.endswith("/replay") and method == "POST":
                    event_id = suffix[:-len("/replay")]
                    event = playground.replay_playground_event(event_id)
                    if event is None:
                        self._send_json({"error": "未找到 Webhook 调试事件"}, 404)
                    else:
                        self._send_json(event)
                    return True
                if "/" not in suffix and method == "GET":
                    event = playground.playground_event(suffix)
                    if event is None:
                        self._send_json({"error": "未找到 Webhook 调试事件"}, 404)
                    else:
                        self._send_json(event)
                    return True
                self._send_json({"error": "未找到 Webhook 调试接口"}, 404)
                return True

            if path == "/_mockdock/webhook/config":
                if method == "GET":
                    self._send_json(playground.config())
                elif method == "POST":
                    payload = self._request_body() or {}
                    if not isinstance(payload, dict):
                        self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                        return True
                    try:
                        self._send_json(playground.configure(payload.get("url", "")))
                    except ValueError as error:
                        self._send_json({"error": str(error)}, 400)
                else:
                    self._send_json({"error": "请求方法不受支持"}, 405)
                return True

            if path == "/_mockdock/webhook/events" and method == "GET":
                self._send_json({"events": playground.events()})
                return True

            parts = path.split("/")
            if len(parts) == 5 and parts[:3] == ["", "_mockdock", "webhook"] and parts[3] == "events":
                if method == "GET":
                    event = playground.event(parts[4])
                    if event is None:
                        self._send_json({"error": "未找到 Webhook 事件"}, 404)
                    else:
                        self._send_json(event)
                    return True

            if len(parts) == 6 and parts[:4] == ["", "_mockdock", "webhook", "events"] and parts[5] == "replay" and method == "POST":
                event = playground.replay(parts[4])
                if event is None:
                    self._send_json({"error": "未找到 Webhook 事件"}, 404)
                else:
                    self._send_json(event)
                return True

            if path.startswith("/_mockdock/webhook/"):
                self._send_json({"error": "未找到 Webhook 管理接口"}, 404)
                return True
            return False

        def _openapi_diff_api(self, path: str, method: str) -> bool:
            if path != "/_mockdock/openapi-diff":
                return False
            if method != "POST":
                self._send_json({"error": "请求方法不受支持"}, 405)
                return True
            try:
                payload = self._read_json()
            except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                return True
            if not isinstance(payload, dict) or not isinstance(payload.get("before"), str) or not isinstance(payload.get("after"), str):
                self._send_json({"error": "before 和 after 必须是 OpenAPI 文档文本"}, 400)
                return True
            try:
                before = yaml.safe_load(payload["before"])
                after = yaml.safe_load(payload["after"])
            except yaml.YAMLError as error:
                self._send_json({"error": f"OpenAPI 文档格式无效：{error}"}, 400)
                return True
            for name, document in (("before", before), ("after", after)):
                if not isinstance(document, dict) or not isinstance(document.get("paths"), dict):
                    self._send_json({"error": f"{name} 文档必须包含对象类型的 paths"}, 400)
                    return True
            self._send_json({"changes": compare_openapi_documents(before, after)})
            return True

        def _openapi_export_api(self, path: str, method: str) -> bool:
            if path != "/_mockdock/openapi-export":
                return False
            if method != "POST":
                self._send_json({"error": "请求方法不受支持"}, 405)
                return True
            try:
                payload = self._read_json()
            except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                return True
            if not isinstance(payload, dict):
                self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                return True

            title = payload.get("title")
            version = payload.get("version")
            route_ids = payload.get("route_ids")
            if title is not None and not isinstance(title, str):
                self._send_json({"error": "标题必须是文本"}, 400)
                return True
            if version is not None and not isinstance(version, str):
                self._send_json({"error": "版本必须是文本"}, 400)
                return True
            if route_ids is not None and (
                not isinstance(route_ids, list)
                or any(not isinstance(identifier, str) for identifier in route_ids)
            ):
                self._send_json({"error": "route_ids 必须是字符串数组"}, 400)
                return True

            variants_by_id = {
                item["id"]: item for item in variant_store.list_routes(openapi_routes)
            }
            selected_route_ids = None
            if route_ids is not None:
                selected_route_ids = set()
                for identifier in route_ids:
                    method_name, separator, route_path = identifier.partition(" ")
                    selected_route_ids.add(
                        f"{method_name.upper()} {route_path}" if separator else identifier
                    )

            export_routes = []
            for route in openapi_routes:
                identifier = route_id(route)
                if selected_route_ids is not None and identifier not in selected_route_ids:
                    continue
                item = {
                    key: route.get(key)
                    for key in (
                        "method",
                        "path",
                        "summary",
                        "operation",
                        "request_example",
                        "request_examples",
                        "response_example",
                        "response_example_configured",
                        "response_preview",
                        "response_headers",
                        "status",
                        "body_type",
                    )
                }
                item["id"] = identifier
                configured = variants_by_id.get(identifier)
                if configured is not None:
                    variants = _without_generated_default_variant(
                        route, configured["variants"]
                    )
                    if variants:
                        item["variants"] = variants
                        item["selected"] = configured["selected"]
                export_routes.append(item)

            if route_ids is not None and not export_routes:
                self._send_json({"error": "所选路由不存在"}, 404)
                return True

            from mockdock.openapi_export import export_openapi_with_warnings

            try:
                exported_document, warnings = export_openapi_with_warnings(
                    document,
                    export_routes,
                    title=title,
                    version=version,
                )
            except ValueError as error:
                self._send_json({"error": str(error)}, 400)
                return True
            response: dict[str, Any] = {"document": exported_document}
            if warnings:
                response["warnings"] = warnings
            self._send_json(response)
            return True

        def _postman_export_api(self, path: str, method: str) -> bool:
            if path != "/_mockdock/postman-export":
                return False
            if method != "POST":
                self._send_json({"error": "请求方法不受支持"}, 405)
                return True
            try:
                payload = self._read_json()
            except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                return True
            if not isinstance(payload, dict):
                self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                return True

            name = payload.get("collection_name", payload.get("name", "Mockdock 接口集合"))
            base_url = payload.get("base_url")
            include_responses = payload.get("include_responses", True)
            route_ids = payload.get("route_ids")
            if not isinstance(name, str) or not name.strip():
                self._send_json({"error": "name 必须是非空字符串"}, 400)
                return True
            if not isinstance(base_url, str) or not base_url.strip():
                self._send_json({"error": "base_url 必须是非空 URL"}, 400)
                return True
            if not isinstance(include_responses, bool):
                self._send_json({"error": "include_responses 必须是布尔值"}, 400)
                return True
            if route_ids is not None and (
                not isinstance(route_ids, list)
                or any(not isinstance(identifier, str) for identifier in route_ids)
            ):
                self._send_json({"error": "route_ids 必须是字符串数组"}, 400)
                return True

            variants_by_id = {
                item["id"]: item for item in variant_store.list_routes(openapi_routes)
            }
            selected_route_ids = None
            if route_ids is not None:
                selected_route_ids = set()
                for identifier in route_ids:
                    method_name, separator, route_path = identifier.partition(" ")
                    selected_route_ids.add(
                        f"{method_name.upper()} {route_path}" if separator else identifier
                    )
            export_routes = []
            for route in routes:
                identifier = route_id(route)
                if selected_route_ids is not None and identifier not in selected_route_ids:
                    continue
                item = {
                    key: route.get(key)
                    for key in (
                        "method",
                        "path",
                        "summary",
                        "request_example",
                        "request_examples",
                        "response_example",
                        "response_preview",
                        "status",
                    )
                }
                item["id"] = identifier
                item["match_query"] = route.get("query_params")
                variant = variants_by_id.get(identifier)
                if variant is not None:
                    item["variants"] = variant["variants"]
                    item["selected"] = variant["selected"]
                export_routes.append(item)

            if route_ids is not None and not export_routes:
                self._send_json({"error": "所选路由不存在"}, 404)
                return True

            from mockdock.postman_export import export_collection

            try:
                collection = export_collection(
                    export_routes,
                    collection_name=name.strip(),
                    base_url=base_url.strip().rstrip("/"),
                    include_responses=include_responses,
                )
            except ValueError as error:
                self._send_json({"error": str(error)}, 400)
                return True
            self._send_json(collection)
            return True

        def _webhook_capture_api(self, path: str, method: str) -> bool:
            base_path = "/_mockdock/webhook/capture/endpoints"
            if path != base_path and not path.startswith(base_path + "/"):
                return False
            parts = path[len(base_path):].strip("/").split("/") if path != base_path else []
            try:
                if not parts:
                    if method == "GET":
                        endpoints = webhook_capture.list_endpoints()
                        for endpoint in endpoints:
                            endpoint["request_count"] = endpoint.pop("requests_count", 0)
                        self._send_json({"endpoints": endpoints})
                    elif method == "POST":
                        try:
                            payload = self._read_json()
                        except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                            self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                            return True
                        if not isinstance(payload, dict):
                            self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                            return True
                        name = payload.get("name")
                        if name is not None and not isinstance(name, str):
                            self._send_json({"error": "name 必须是字符串"}, 400)
                            return True
                        endpoint = webhook_capture.create_endpoint(self._sequence_base_url(), name)
                        endpoint["request_count"] = 0
                        self._send_json({"endpoint": endpoint}, 201)
                    else:
                        self._send_json({"error": "请求方法不受支持"}, 405)
                    return True

                endpoint_id = parts[0]
                if len(parts) == 2 and parts[1] == "requests":
                    if method != "GET":
                        self._send_json({"error": "请求方法不受支持"}, 405)
                        return True
                    requests = webhook_capture.list_requests(endpoint_id)
                    if requests is None:
                        self._send_json({"error": "未找到临时 Webhook 地址"}, 404)
                    else:
                        self._send_json({"requests": requests})
                    return True

                if len(parts) in {3, 4} and parts[1] == "requests":
                    event_id = parts[2]
                    if len(parts) == 3:
                        if method != "GET":
                            self._send_json({"error": "请求方法不受支持"}, 405)
                            return True
                        request = webhook_capture.get_request(endpoint_id, event_id)
                        if request is None:
                            self._send_json({"error": "未找到捕获请求"}, 404)
                        else:
                            self._send_json({"request": request})
                        return True
                    if parts[3] == "draft":
                        if method != "POST":
                            self._send_json({"error": "请求方法不受支持"}, 405)
                            return True
                        draft = webhook_capture.create_route_draft(endpoint_id, event_id)
                        if draft is None:
                            self._send_json({"error": "未找到捕获请求"}, 404)
                        else:
                            request = webhook_capture.get_request(endpoint_id, event_id)
                            if request is not None:
                                draft["body_text"] = request.get("raw_body", "")
                            self._send_json({"draft": draft})
                        return True
                self._send_json({"error": "未找到临时 Webhook 捕获接口"}, 404)
            except OSError as error:
                self._send_json({"error": f"无法保存 Webhook 捕获数据：{error}"}, 500)
            return True

        def _capture_webhook_request(self, path: str, method: str, query: dict[str, list[str]]) -> bool:
            prefix = "/__mockdock/webhook/"
            if not path.startswith(prefix):
                return False
            token = path[len(prefix):]
            if not token or "/" in token:
                self._send_json({"error": "未找到临时 Webhook 地址"}, 404)
                return True
            endpoint = webhook_capture.get_by_token(token)
            if endpoint is None:
                self._send_json({"error": "未找到临时 Webhook 地址"}, 404)
                return True
            size = int(self.headers.get("Content-Length", "0") or 0)
            raw_bytes = self.rfile.read(size) if size else b""
            raw_body = raw_bytes.decode("utf-8", errors="replace")
            try:
                body = json.loads(raw_bytes) if raw_bytes else None
            except (json.JSONDecodeError, UnicodeDecodeError):
                body = raw_body if raw_body else None
            headers = dict(self.headers.items())
            event = webhook_capture.capture_request(
                endpoint["id"],
                method,
                path,
                headers,
                query,
                body,
                raw_body,
                self.headers.get("Content-Type", ""),
            )
            if event is None:
                self._send_json({"error": "未找到临时 Webhook 地址"}, 404)
            else:
                self._send_json({"received": True, "request_id": event["id"]}, 202)
            return True

        def _dispatch(self, method: str) -> None:
            request_started = time.perf_counter()
            parsed = urlsplit(self.path)
            path = parsed.path
            query = parse_qs(parsed.query, keep_blank_values=True)
            self._mockdock_replay_token = self.headers.get("X-Mockdock-Replay-Token")
            nonlocal request_log_next_id
            if self._global_scenario_api(path, method):
                return
            if path == "/_mockdock/workbuddy":
                if method == "GET":
                    self._send_json(workbuddy_store.get_state())
                    return
                if method != "PUT":
                    self._send_json({"error": "请求方法不受支持"}, 405)
                    return
                try:
                    payload = self._read_json()
                    if not isinstance(payload, dict):
                        raise ValueError("请求内容必须是 JSON 对象")
                    scenario = payload.get("scenario")
                    state = workbuddy_store.update(
                        model=payload.get("model", payload.get("selected_model")),
                        scenario=scenario,
                    )
                except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
                    self._send_json({"error": str(error) or "请求内容必须是有效 JSON"}, 400)
                    return
                except OSError as error:
                    self._send_json({"error": f"无法保存 WorkBuddy 设置：{error}"}, 500)
                    return
                self._send_json(state)
                return
            if path == "/_mockdock/workbuddy/replays":
                if method != "GET":
                    self._send_json({"error": "请求方法不受支持"}, 405)
                    return
                self._send_json({"replays": workbuddy_store.list_replays()})
                return
            if path == "/_mockdock/workbuddy/replays/export":
                if method != "GET":
                    self._send_json({"error": "请求方法不受支持"}, 405)
                    return
                self._send_json(json.loads(workbuddy_store.export_replays()))
                return
            if path == "/v1/models":
                if method != "GET":
                    self._send_json({"error": "请求方法不受支持"}, 405)
                    return
                models = []
                for model in workbuddy_store.get_state()["models"]:
                    listed_model = dict(model)
                    listed_model["capabilities"] = {"chat_completions": True}
                    models.append(listed_model)
                self._send_json({"object": "list", "data": models})
                return
            if path == "/v1/chat/completions":
                if method != "POST":
                    self._send_json({"error": "请求方法不受支持"}, 405)
                    return
                try:
                    payload = self._read_json()
                except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                    self._send_json(
                        {"error": {"message": "请求内容必须是有效 JSON", "type": "invalid_request_error"}},
                        400,
                    )
                    return
                if not isinstance(payload, dict):
                    self._send_json(
                        {"error": {"message": "请求内容必须是 JSON 对象", "type": "invalid_request_error"}},
                        400,
                    )
                    return
                messages = payload.get("messages")
                if messages is not None and not isinstance(messages, list):
                    self._send_json(
                        {"error": {"message": "messages 必须是 JSON 数组", "type": "invalid_request_error"}},
                        400,
                    )
                    return
                state = workbuddy_store.get_state()
                model = payload.get("model", state["selected_model"])
                if not isinstance(model, str) or not model:
                    self._send_json(
                        {"error": {"message": "model 必须是非空文本", "type": "invalid_request_error"}},
                        400,
                    )
                    return
                scenario = state["scenario"]
                if scenario == "rate_limit":
                    error_body = {
                        "error": {
                            "message": "Rate limit exceeded. Please retry after some time.",
                            "type": "rate_limit_error",
                            "param": None,
                            "code": "rate_limit_exceeded",
                        }
                    }
                    try:
                        self._record_workbuddy_replay(
                            method, path, query, payload, scenario, 429, error_body
                        )
                    except OSError as error:
                        self._send_json({"error": f"无法保存 WorkBuddy 回放：{error}"}, 500)
                        return
                    self._send_json(error_body, 429, {"Retry-After": "1"})
                    return

                degraded = scenario == "timeout"
                if degraded:
                    time.sleep(0.35)
                response_body = build_chat_completion_response(
                    model,
                    messages,
                    "Degraded fallback response from local WorkBuddy."
                    if degraded
                    else "Hello from local WorkBuddy.",
                )
                if degraded:
                    response_body.update(
                        {"status": "degraded", "degraded": True, "fallback": True}
                    )
                try:
                    self._record_workbuddy_replay(
                        method, path, query, payload, scenario, 200, response_body
                    )
                except OSError as error:
                    self._send_json({"error": f"无法保存 WorkBuddy 回放：{error}"}, 500)
                    return
                try:
                    self._send_json(response_body)
                except (BrokenPipeError, ConnectionResetError, TimeoutError, OSError):
                    return
                return
            if path in {"/_mockdock/openapi/preview", "/_mockdock/openapi/import"}:
                if method != "POST":
                    self._send_json({"error": "请求方法不受支持"}, 405)
                    return
                try:
                    payload = self._read_json()
                except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                    self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                    return
                if not isinstance(payload, dict):
                    self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                    return

                if path.endswith("/preview"):
                    source = payload.get("spec")
                    filename = payload.get("filename", "OpenAPI 文件")
                    if not isinstance(source, str) or not isinstance(filename, str):
                        self._send_json({"error": "OpenAPI 文件内容和文件名必须是文本"}, 400)
                        return
                    try:
                        from mockdock.openapi_import import import_openapi

                        imported = import_openapi(source, filename)
                    except (TypeError, ValueError) as error:
                        self._send_json({"error": str(error) or "无法解析 OpenAPI 文件"}, 400)
                        return
                    visible_routes = [
                        {
                            key: route.get(key)
                            for key in (
                                "method",
                                "path",
                                "summary",
                                "request_example",
                                "request_examples",
                                "response_example",
                                "status",
                            )
                        }
                        for route in imported["routes"]
                    ]
                    self._send_json({"routes": visible_routes})
                    return

                entries = payload.get("routes")
                if not isinstance(entries, list) or not entries:
                    self._send_json({"error": "请选择至少一条有效路由后再导入"}, 400)
                    return
                try:
                    new_routes = [_import_route(entry) for entry in entries]
                except (TypeError, ValueError) as error:
                    self._send_json({"error": str(error) or "导入路由无效"}, 400)
                    return
                conflict_keys = [_openapi_import_conflict_key(route) for route in new_routes]
                if len(set(conflict_keys)) != len(conflict_keys):
                    self._send_json({"error": "导入路由中存在重复的 HTTP 方法和路径"}, 400)
                    return

                with openapi_import_lock:
                    existing_keys = {_openapi_import_conflict_key(route) for route in routes}
                    conflict = next(
                        (
                            route_id(route) for route in new_routes
                            if _openapi_import_conflict_key(route) in existing_keys
                        ),
                        None,
                    )
                    if conflict:
                        self._send_json({"error": f"路由已存在：{conflict}"}, 400)
                        return
                    registered_variants: list[dict[str, Any]] = []
                    registered_rules: list[dict[str, Any]] = []
                    registered_playback: list[dict[str, Any]] = []
                    registered_stateful: list[dict[str, Any]] = []
                    registered_templates: list[dict[str, Any]] = []
                    added_to_routes = False
                    try:
                        for route in new_routes:
                            variant_store.register_route(route)
                            registered_variants.append(route)
                            template_store.register_route(route)
                            registered_templates.append(route)
                            rule_store.register_route(route)
                            registered_rules.append(route)
                            playback_store.register_route(route)
                            registered_playback.append(route)
                            stateful_store.register_route(route)
                            registered_stateful.append(route)
                        openapi_routes.extend(new_routes)
                        added_to_routes = True
                        saved_to = _persist_openapi_import_routes(
                            openapi_import_store_path, openapi_routes
                        )
                        routes[:] = openapi_routes + har_routes
                    except (OSError, ValueError) as error:
                        if added_to_routes:
                            del openapi_routes[-len(new_routes):]
                        for route in reversed(registered_stateful):
                            stateful_store.unregister_route(route)
                        for route in reversed(registered_playback):
                            playback_store.unregister_route(route)
                        for route in reversed(registered_rules):
                            rule_store.unregister_route(route)
                        for route in reversed(registered_templates):
                            template_store.unregister_route(route)
                        for route in reversed(registered_variants):
                            variant_store.unregister_route(route)
                        routes[:] = openapi_routes + har_routes
                        self._send_json({"error": f"无法保存导入路由：{error}"}, 500)
                        return
                visible_routes = [
                    {
                        key: route.get(key)
                        for key in (
                            "method",
                            "path",
                            "summary",
                            "request_example",
                            "request_examples",
                            "response_example",
                            "status",
                        )
                    }
                    for route in new_routes
                ]
                self._send_json({"routes": visible_routes, "saved_to": saved_to})
                return
            capture_rule_match = re.fullmatch(
                r"/_mockdock/request-log/([^/]+)/capture-rule", path
            )
            if capture_rule_match:
                if method != "POST":
                    self._send_json({"error": "请求方法不受支持"}, 405)
                    return
                try:
                    source_request_id = int(capture_rule_match.group(1))
                except ValueError:
                    self._send_json({"error": "未找到请求历史记录"}, 404)
                    return
                try:
                    payload = self._read_json()
                except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                    self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                    return
                if not isinstance(payload, dict):
                    self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                    return
                with request_log_lock:
                    source_entry = next(
                        (
                            deepcopy(entry)
                            for entry in request_log
                            if entry.get("id") == source_request_id
                        ),
                        None,
                    )
                if source_entry is None:
                    self._send_json({"error": "未找到请求历史记录"}, 404)
                    return
                snapshot = source_entry.get("response_details")
                if not isinstance(snapshot, dict):
                    self._send_json({"error": "请求历史没有可保存的响应快照"}, 409)
                    return

                source_method = str(source_entry.get("method", "")).upper()
                source_path = source_entry.get("path")
                source_query = source_entry.get("query", {})
                route = (
                    self._matching_route(source_method, source_path, source_query)
                    if isinstance(source_path, str) and isinstance(source_query, dict)
                    else None
                )
                if route is None:
                    self._send_json({"error": "请求历史没有对应的模拟接口"}, 409)
                    return
                if route.get("har_imported"):
                    self._send_json({"error": "当前导入接口不支持按请求规则匹配"}, 409)
                    return

                name = payload.get("name", f"请求历史 {source_request_id}")
                if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
                    self._send_json({"error": "规则名称不能为空且不能超过 100 个字符"}, 400)
                    return

                conditions: list[dict[str, Any]] = []
                ignored_query_keys = {"__scenario", "__variant", "__mockdock_variant"}
                query = source_entry.get("query")
                if isinstance(query, dict):
                    for key, raw_values in query.items():
                        key = str(key)
                        if (
                            key.lower() in ignored_query_keys
                            or _is_sensitive_example_name(key)
                        ):
                            continue
                        values = raw_values if isinstance(raw_values, list) else [raw_values]
                        for value in values:
                            if isinstance(value, str) and value != REDACTED_VALUE:
                                conditions.append(
                                    {"source": "query", "key": key, "op": "equals", "value": value}
                                )

                request_headers = source_entry.get("headers")
                ignored_headers = {
                    "host",
                    "content-length",
                    "connection",
                    "transfer-encoding",
                    "accept-encoding",
                    "user-agent",
                }
                if isinstance(request_headers, dict):
                    for key, value in request_headers.items():
                        header_name = str(key)
                        normalized_name = header_name.lower()
                        if (
                            normalized_name in ignored_headers
                            or normalized_name.startswith("x-mockdock-")
                            or _is_sensitive_example_name(header_name)
                            or not isinstance(value, str)
                            or value == REDACTED_VALUE
                        ):
                            continue
                        conditions.append(
                            {
                                "source": "header",
                                "key": header_name,
                                "op": "equals",
                                "value": value,
                            }
                        )

                def append_body_conditions(value: Any, prefix: str = "") -> None:
                    if isinstance(value, dict):
                        for key, item in value.items():
                            key = str(key)
                            if not key or "." in key or _is_sensitive_example_name(key):
                                continue
                            field = f"{prefix}.{key}" if prefix else key
                            append_body_conditions(item, field)
                    elif (
                        len(prefix) <= 200
                        and value != REDACTED_VALUE
                        and not (
                            isinstance(value, list)
                            and any(item == REDACTED_VALUE for item in value)
                        )
                    ):
                        conditions.append(
                            {"source": "json", "key": prefix, "op": "equals", "value": value}
                        )

                if source_entry.get("body_type") == "json":
                    request_body = source_entry.get("body")
                    if isinstance(request_body, dict):
                        append_body_conditions(request_body)

                response_status = snapshot.get("status")
                response_headers = snapshot.get("headers")
                if (
                    not isinstance(response_status, int)
                    or isinstance(response_status, bool)
                    or not isinstance(response_headers, dict)
                ):
                    self._send_json({"error": "请求历史中的响应快照格式无效"}, 409)
                    return
                excluded_response_headers = {
                    "content-length",
                    "connection",
                    "transfer-encoding",
                    "date",
                    "server",
                    "set-cookie",
                }
                safe_response_headers = {
                    str(key): str(value)
                    for key, value in response_headers.items()
                    if str(key).lower() not in excluded_response_headers
                    and not str(key).lower().startswith("x-mockdock-")
                    and not _is_sensitive_example_name(key)
                }
                response_body_type = snapshot.get("body_type")
                if response_body_type not in {"json", "text"}:
                    response_body_type = "json"
                variant_id = "captured-" + secrets.token_urlsafe(12)
                variant = {
                    "id": variant_id,
                    "name": name.strip(),
                    "description": f"由请求历史记录 {source_request_id} 创建",
                    "status": response_status,
                    "headers": safe_response_headers,
                    "body": snapshot.get("body"),
                    "body_type": response_body_type,
                    "enabled": True,
                    "latency_ms": 0,
                    "latency_mode": "fixed",
                    "latency_min_ms": 0,
                    "latency_max_ms": 0,
                }
                rule = {
                    "id": "captured-" + secrets.token_urlsafe(12),
                    "name": name.strip(),
                    "enabled": True,
                    "response_variant_id": variant_id,
                    "conditions": conditions,
                }
                identifier = route_id(route)
                try:
                    variant_store.preview(identifier, variant)
                    with request_rule_capture_lock:
                        existing_rules = next(
                            item["rules"]
                            for item in rule_store.list_routes(openapi_routes)
                            if item["id"] == identifier
                        )
                        created_variant = variant_store.create(identifier, variant)
                        try:
                            saved_rules = rule_store.replace(
                                identifier, [*existing_rules, rule]
                            )
                        except BaseException:
                            variant_store.delete(identifier, variant_id)
                            raise
                    saved_rule = next(item for item in saved_rules if item["id"] == rule["id"])
                except (KeyError, ValueError, OSError, VariantConflictError) as error:
                    self._send_json({"error": f"无法保存请求规则：{error}"}, 400)
                    return
                self._send_json({"rule": saved_rule, "variant": created_variant}, 201)
                return

            replay_match = re.fullmatch(r"/_mockdock/request-log/([^/]+)/replay", path)
            if replay_match:
                if method != "POST":
                    self._send_json({"error": "请求方法不受支持"}, 405)
                    return
                try:
                    source_request_id = int(replay_match.group(1))
                except ValueError:
                    self._send_json({"error": "未找到请求历史记录"}, 404)
                    return
                with request_log_lock:
                    source_entry = next(
                        (
                            deepcopy(entry)
                            for entry in request_log
                            if entry.get("id") == source_request_id
                        ),
                        None,
                    )
                if source_entry is None:
                    self._send_json({"error": "未找到请求历史记录"}, 404)
                    return
                try:
                    edits = self._read_json()
                    replay = prepare_request_replay(source_entry, edits)
                except (RequestReplayError, json.JSONDecodeError, UnicodeDecodeError, ValueError) as error:
                    self._send_json({"error": str(error) or "请求内容必须是有效 JSON"}, 400)
                    return
                if self._matching_route(
                    replay["method"], replay["path"], replay["query"]
                ) is None:
                    self._send_json({"error": "重放目标必须匹配已配置的模拟路由"}, 400)
                    return

                replay_token = secrets.token_urlsafe(32)
                request_url = (
                    self._sequence_base_url()
                    + replay["path"]
                    + ("?" + urlencode(replay["query"], doseq=True) if replay["query"] else "")
                )
                request = Request(
                    request_url,
                    data=replay["body_bytes"] or None,
                    headers={
                        **replay["headers"],
                        "X-Mockdock-Replay-Token": replay_token,
                    },
                    method=replay["method"],
                )
                with request_log_lock:
                    pending_replay_tokens[replay_token] = None
                try:
                    try:
                        response = build_opener(_LocalReplayRedirectHandler).open(
                            request, timeout=10
                        )
                    except HTTPError as error:
                        response = error
                    with response:
                        response_status = response.status
                        response_headers = dict(response.headers.items())
                        response_body_bytes = response.read()
                    content_type = next(
                        (
                            value
                            for name, value in response_headers.items()
                            if name.lower() == "content-type"
                        ),
                        "",
                    )
                    media_type = content_type.split(";", 1)[0].strip().lower()
                    if not response_body_bytes:
                        response_body_type = "none"
                        response_body = None
                    else:
                        try:
                            response_text = response_body_bytes.decode("utf-8")
                        except UnicodeDecodeError:
                            response_text = response_body_bytes.decode("utf-8", errors="replace")
                            response_body_type = "text"
                            response_body = response_text
                        else:
                            if media_type == "application/json" or media_type.endswith("+json"):
                                try:
                                    response_body = json.loads(response_text)
                                    response_body_type = "json"
                                except json.JSONDecodeError:
                                    response_body = response_text
                                    response_body_type = "text"
                            else:
                                response_body = response_text
                                response_body_type = "text"
                    safe_response_headers = _redact_curl_example(response_headers)
                    response_body = redact_replay_body(
                        response_body,
                        response_body_type,
                        response_headers,
                    )
                    response_snapshot = {
                        "status": response_status,
                        "body_type": response_body_type,
                        "body_exists": bool(response_body_bytes),
                        "headers": safe_response_headers,
                        "body": response_body,
                    }
                    with request_log_lock:
                        replay_request_id = pending_replay_tokens.get(replay_token)
                        replay_entry = next(
                            (
                                entry
                                for entry in request_log
                                if entry.get("id") == replay_request_id
                            ),
                            None,
                        )
                        if replay_entry is not None:
                            replay_entry["response_details"] = deepcopy(response_snapshot)
                    if replay_request_id is None:
                        self._send_json({"error": "无法记录重放请求"}, 502)
                        return
                    self._send_json(
                        {
                            "source_request_id": source_request_id,
                            "replay_request_id": replay_request_id,
                            "response": response_snapshot,
                        }
                    )
                except (OSError, URLError, TimeoutError):
                    self._send_json({"error": "无法完成本地请求重放"}, 502)
                finally:
                    with request_log_lock:
                        pending_replay_tokens.pop(replay_token, None)
                return
            if path == "/_mockdock/request-log/export":
                if method != "POST":
                    self._send_json({"error": "请求方法不受支持"}, 405)
                    return
                try:
                    payload = self._read_json()
                except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                    self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                    return
                if not isinstance(payload, dict):
                    self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                    return
                request_ids = payload.get("ids")
                if (
                    not isinstance(request_ids, list)
                    or not request_ids
                    or any(
                        isinstance(request_id, bool)
                        or not isinstance(request_id, int)
                        or request_id < 1
                        for request_id in request_ids
                    )
                ):
                    self._send_json({"error": "ids 必须是非空请求历史 ID 数组"}, 400)
                    return

                selected_ids = set(request_ids)
                with request_log_lock:
                    records = [
                        deepcopy(entry)
                        for entry in request_log
                        if entry.get("id") in selected_ids
                    ]
                if {entry.get("id") for entry in records} != selected_ids:
                    self._send_json({"error": "所选请求历史包含无效或已过期的记录"}, 400)
                    return

                try:
                    from mockdock.request_history_har import request_history_to_har

                    har = request_history_to_har(records, self._sequence_base_url())
                except (KeyError, TypeError, ValueError) as error:
                    self._send_json({"error": f"无法导出请求历史：{error}"}, 400)
                    return
                self._send_json(har)
                return
            if path == "/_mockdock/request-log":
                if method == "GET":
                    with request_log_lock:
                        requests = [dict(entry) for entry in reversed(request_log)]
                    self._send_json({"requests": requests})
                elif method == "DELETE":
                    with request_log_lock:
                        request_log.clear()
                    self._send_json({"cleared": True})
                else:
                    self._send_json({"error": "请求方法不受支持"}, 405)
                return
            if path == "/_mockdock/curl/preview":
                if method != "POST":
                    self._send_json({"error": "请求方法不受支持"}, 405)
                    return
                try:
                    payload = self._read_json()
                except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                    self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                    return
                if not isinstance(payload, dict) or not isinstance(payload.get("command"), str):
                    self._send_json({"error": "command 必须是字符串"}, 400)
                    return
                try:
                    request = parse_curl(payload["command"])
                except ValueError as error:
                    self._send_json({"error": str(error)}, 400)
                    return
                self._send_json({"request": request})
                return
            if path == "/_mockdock/code-examples":
                if method != "POST":
                    self._send_json({"error": "请求方法不受支持"}, 405)
                    return
                try:
                    payload = self._read_json()
                except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                    self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                    return
                if not isinstance(payload, dict):
                    self._send_json({"error": "请求示例参数必须是 JSON 对象"}, 400)
                    return
                try:
                    examples = generate_code_examples(payload)
                except ValueError as error:
                    self._send_json({"error": str(error)}, 400)
                    return
                self._send_json({"examples": examples})
                return
            if self._response_templates_api(path, method):
                return
            if self._request_response_rules_api(path, method):
                return
            if self._stateful_scenarios_api(path, method):
                return
            if self._ordered_response_playback_api(path, method):
                return
            if self._route_delays_api(path, method):
                return
            if self._response_variants_api(path, method):
                return
            if self._webhook_capture_api(path, method):
                return
            if self._webhook_api(path, method):
                return
            if self._openapi_diff_api(path, method):
                return
            if self._openapi_export_api(path, method):
                return
            if self._postman_export_api(path, method):
                return
            if self._stateful_collections_api(path, method, query):
                return
            if path.startswith("/__mockdock/webhook/") and self._capture_webhook_request(
                path, method, query
            ):
                return
            if path == "/_mockdock/sequences" and method == "GET":
                with sequence_lock:
                    sequences = list(saved_sequences)
                self._send_json({"sequences": sequences})
                return
            if path == "/_mockdock/sequences" and method == "POST":
                try:
                    sequence = validate_sequence(self._read_json())
                except (json.JSONDecodeError, TypeError, ValueError) as error:
                    message = str(error) or "请求内容必须是有效 JSON"
                    self._send_json({"error": message}, 400)
                    return
                with sequence_lock:
                    updated = [
                        saved
                        for saved in saved_sequences
                        if saved["name"] != sequence["name"]
                    ]
                    updated.append(sequence)
                    try:
                        saved_to = _persist_sequences(sequence_store_path, updated)
                    except OSError as error:
                        self._send_json({"error": f"无法保存流程：{error}"}, 500)
                        return
                    saved_sequences[:] = updated
                self._send_json({"sequence": sequence, "saved_to": saved_to})
                return
            if path == "/_mockdock/run-sequence" and method == "POST":
                try:
                    request = self._read_json()
                except json.JSONDecodeError:
                    self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                    return
                self._run_sequence(request)
                return
            if path == "/_mockdock/api-console":
                if method != "GET":
                    self._send_json({"error": "请求方法不受支持"}, 405)
                    return
                variants_by_route = {
                    item["id"]: item
                    for item in variant_store.list_routes(openapi_routes)
                }
                catalog = []
                for route in routes:
                    identifier = route_id(route)
                    configured = variants_by_route.get(identifier)
                    available_responses = [
                        {
                            key: variant.get(key)
                            for key in (
                                "id", "name", "description", "status", "headers",
                                "body", "body_type",
                            )
                        }
                        for variant in (configured["variants"] if configured else [])
                        if variant.get("enabled")
                    ]
                    selected_response = (
                        configured["selected"] if configured else "default"
                    )
                    if not available_responses:
                        available_responses = [
                            {
                                "id": "default",
                                "name": "默认响应",
                                "description": "",
                                "status": route["status"],
                                "headers": {},
                                "body": route["response_example"],
                                "body_type": "json",
                            }
                        ]
                    catalog.append(
                        {
                            key: route.get(key)
                            for key in (
                                "method", "path", "summary", "request_example",
                                "request_examples", "response_example",
                            )
                        }
                        | {
                            "id": identifier,
                            "status": route["status"],
                            "match_method": route["method"],
                            "match_path": route["path"],
                            "match_query": route.get("query_params"),
                            "query_matching": (
                                "精确匹配查询参数"
                                if route.get("har_imported")
                                else "忽略查询参数"
                            ),
                            "is_har": bool(route.get("har_imported")),
                            "is_curl": bool(route.get("curl_imported")),
                            "is_openapi_import": bool(route.get("openapi_imported")),
                            "available_responses": available_responses,
                            "selected_response": selected_response,
                        }
                    )
                self._send_json({"routes": catalog})
                return
            if path == "/_mockdock/routes":
                if method == "GET":
                    visible = [
                        {
                            key: route.get(key)
                            for key in (
                                "method",
                                "path",
                                "summary",
                                "request_example",
                                "request_examples",
                                "response_example",
                            )
                        }
                        | {
                            "id": route_id(route),
                            "response_preview": route.get(
                                "response_preview",
                                json.dumps(
                                    route["response_example"],
                                    ensure_ascii=False,
                                    separators=(",", ":"),
                                ),
                            ),
                            "status": route["status"],
                            "match_method": route["method"],
                            "match_path": route["path"],
                            "match_query": route.get("query_params"),
                            "query_matching": "精确匹配查询参数" if route.get("har_imported") else "忽略查询参数",
                            "is_har": bool(route.get("har_imported")),
                            "is_curl": bool(route.get("curl_imported")),
                            "is_openapi_import": bool(route.get("openapi_imported")),
                        }
                        for route in routes
                    ]
                    self._send_json({"routes": visible})
                    return
                if method != "POST":
                    self._send_json({"error": "请求方法不受支持"}, 405)
                    return
                try:
                    payload = self._read_json()
                except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                    self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                    return
                if not isinstance(payload, dict):
                    self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                    return
                try:
                    method_value, path_value = _validate_curl_route(
                        payload.get("method"), payload.get("path")
                    )
                except ValueError as error:
                    self._send_json({"error": str(error)}, 400)
                    return
                route = _curl_route(method_value, path_value, payload)
                with curl_lock:
                    identifier = route_id(route)
                    if any(route_id(item) == identifier for item in routes):
                        self._send_json({"error": f"路由已存在：{identifier}"}, 409)
                        return
                    registered_variant = False
                    registered_rules = False
                    registered_playback = False
                    registered_stateful = False
                    registered_template = False
                    try:
                        variant_store.register_route(route)
                        registered_variant = True
                        template_store.register_route(route)
                        registered_template = True
                        rule_store.register_route(route)
                        registered_rules = True
                        playback_store.register_route(route)
                        registered_playback = True
                        stateful_store.register_route(route)
                        registered_stateful = True
                        openapi_routes.append(route)
                        saved_to = _persist_curl_routes(
                            curl_store_path, openapi_routes
                        )
                        routes[:] = openapi_routes + har_routes
                    except (OSError, ValueError) as error:
                        if route in openapi_routes:
                            openapi_routes.remove(route)
                        if registered_rules:
                            rule_store.unregister_route(route)
                        if registered_template:
                            template_store.unregister_route(route)
                        if registered_playback:
                            playback_store.unregister_route(route)
                        if registered_stateful:
                            stateful_store.unregister_route(route)
                        if registered_variant:
                            variant_store.unregister_route(route)
                        self._send_json(
                            {"error": f"无法保存 curl 路由：{error}"}, 500
                        )
                        return
                self._send_json(
                    {
                        "route": {
                            "method": route["method"],
                            "path": route["path"],
                            "summary": route["summary"],
                            "request_example": route["request_example"],
                            "request_examples": route["request_examples"],
                            "response_example": route["response_example"],
                            "status": route["status"],
                        },
                        "saved_to": saved_to,
                    },
                    201,
                )
                return
            if path == "/__mockdock/openapi" and method in {"GET", "HEAD"}:
                web_document = {
                    **document,
                    "x-mockdock-global-scenario": global_scenario_state.get(),
                }
                self._send_json(web_document)
                return
            if path == "/__mockdock/health" and method in {"GET", "HEAD"}:
                self._send_json({"status": "ok"})
                return
            if path in {"/docs", "/docs/"} and method in {"GET", "HEAD"}:
                from .shareable_api_console import render_api_console_page

                payload = render_api_console_page().encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                if method != "HEAD":
                    self.wfile.write(payload)
                return
            if path == "/_mockdock/share" and method in {"GET", "HEAD"}:
                from .request_share import render_share_page

                payload = render_share_page().encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                if method != "HEAD":
                    self.wfile.write(payload)
                return
            if path == "/" and method in {"GET", "HEAD"}:
                from .web import index_html

                payload = index_html().encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                if method != "HEAD":
                    self.wfile.write(payload)
                return

            if path == "/_mockdock/try" and method == "POST":
                trial_started = time.perf_counter()
                size = int(self.headers.get("Content-Length", "0") or 0)
                body = self.rfile.read(size) if size else b""
                try:
                    request = json.loads(body or b"{}")
                except json.JSONDecodeError:
                    self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                    return
                if not isinstance(request, dict):
                    self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                    return
                request_target = urlsplit(str(request.get("path", "/")))
                request_path = request_target.path or "/"
                request_method = str(request.get("method", "GET")).upper()
                request_query = parse_qs(request_target.query, keep_blank_values=True)
                supplied_query = request.get("query")
                if isinstance(supplied_query, dict):
                    request_query.update(
                        {
                            str(name): [str(item) for item in value]
                            if isinstance(value, list)
                            else [str(value)]
                            for name, value in supplied_query.items()
                        }
                    )
                request_body = request.get("body")
                request_headers = request.get("headers", {})
                if not isinstance(request_headers, dict):
                    self._send_json({"error": "请求头必须是 JSON 对象"}, 400)
                    return
                route = self._matching_route(
                    request_method,
                    request_path,
                    request_query,
                )
                if route:
                    if "draft_variant" in request:
                        try:
                            response = variant_store.preview(
                                route_id(route), request["draft_variant"]
                            )
                        except (KeyError, ValueError) as exc:
                            self._send_json({"error": str(exc)}, 400)
                            return
                        response["match_source"] = "draft"
                    else:
                        response = self._response(
                            route,
                            request.get("scenario"),
                            request.get("variant") or request.get("variant_id"),
                            request_query=request_query,
                            request_body=request_body,
                            request_headers=request_headers,
                            request_method=request_method,
                        )
                    response = self._apply_response_template(
                        route, response, request_path, request_query, request_body
                    )
                    latency_ms = response.get("latency_ms", 0)
                    with route_delays_lock:
                        route_delay_ms = route_delays.get(route_id(route), 0)
                    total_latency_ms = latency_ms + route_delay_ms
                    if total_latency_ms:
                        time.sleep(total_latency_ms / 1000)
                    elapsed_ms = round((time.perf_counter() - trial_started) * 1000)
                    matched_rule = response.pop("matched_rule", None)
                    self._send_json(
                        {
                            "status": response["status"],
                            "body": response["body"],
                            "headers": response.get("headers", {}),
                            "latency_ms": latency_ms,
                            "elapsed_ms": elapsed_ms,
                            "scenario_id": response.get("id"),
                            "scenario_name": response.get("name"),
                            "body_type": response.get("body_type", "json"),
                            "matched_rule": (
                                {"id": matched_rule["id"], "name": matched_rule["name"]}
                                if matched_rule is not None
                                else None
                            ),
                            "match_source": response.get("match_source", "default"),
                        }
                    )
                else:
                    self._send_json({"error": "未找到模拟路由"}, 404)
                return

            if path in {"/_mockdock/har/preview", "/_mockdock/har/import"} and method == "POST":
                size = int(self.headers.get("Content-Length", "0") or 0)
                body = self.rfile.read(size) if size else b""
                try:
                    request = json.loads(body or b"{}")
                except json.JSONDecodeError:
                    self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                    return
                if not isinstance(request, dict) or not isinstance(request.get("har"), dict):
                    self._send_json({"error": "请求中缺少有效 HAR 文档"}, 400)
                    return
                try:
                    from mockdock.har_import.parser import parse_har

                    entries = parse_har(request["har"])
                except (TypeError, ValueError) as exc:
                    self._send_json({"error": str(exc)}, 400)
                    return
                if path.endswith("/preview"):
                    self._send_json({"entries": entries})
                    return

                selected = request.get("selected")
                if not isinstance(selected, list) or any(
                    isinstance(index, bool) or not isinstance(index, int) for index in selected
                ):
                    self._send_json({"error": "请选择要导入的接口"}, 400)
                    return
                by_index = {entry["index"]: entry for entry in entries}
                selected_entries = []
                for index in dict.fromkeys(selected):
                    entry = by_index.get(index)
                    if entry is None or not entry.get("selectable"):
                        self._send_json({"error": "所选条目缺少可回放的响应体"}, 400)
                        return
                    selected_entries.append(entry)
                if not selected_entries:
                    self._send_json({"error": "请至少选择一个可导入的接口"}, 400)
                    return

                with har_lock:
                    merged = list(saved_har_entries)
                    for entry in selected_entries:
                        identity = (
                            entry["method"].upper(),
                            entry["path"],
                            json.dumps(_query_mapping(entry.get("query")), sort_keys=True, ensure_ascii=False),
                        )
                        merged = [
                            current
                            for current in merged
                            if (
                                current["method"].upper(),
                                current["path"],
                                json.dumps(_query_mapping(current.get("query")), sort_keys=True, ensure_ascii=False),
                            ) != identity
                        ]
                        merged.append(
                            {
                                "method": entry["method"].upper(),
                                "path": entry["path"],
                                "query": _query_mapping(entry.get("query")),
                                "status": int(entry["status"]),
                                "content_type": entry.get("content_type", "application/json"),
                                "body_type": entry.get("body_type", "json"),
                                "response_body": entry["response_body"],
                            }
                        )
                    try:
                        saved_to = _persist_har_routes(har_store_path, merged)
                    except OSError as exc:
                        self._send_json({"error": f"无法保存导入路由：{exc}"}, 500)
                        return
                    saved_har_entries[:] = merged
                    routes[:] = openapi_routes + [_har_route(entry) for entry in merged]
                imported = [
                    {
                        "method": entry["method"],
                        "path": entry["path"],
                        "query": entry.get("query", {}),
                        "status": entry["status"],
                        "response_preview": json.dumps(entry["response_body"], ensure_ascii=False, separators=(",", ":")),
                    }
                    for entry in selected_entries
                ]
                self._send_json({"routes": imported, "saved_to": saved_to})
                return

            if self._stateful_collection_route(method, path, query):
                return
            if self._acceptance_cases_api(path, method):
                return
            route = self._matching_route(method, path, query)
            if route:
                request_body = self._request_body()
                logged_request_id = self._record_request(
                    method, path, route, query, request_body
                )
                selected = self.headers.get("X-Mockdock-Scenario") or next(
                    iter(query.get("__scenario", [])), None
                )
                if selected is None:
                    selected = self.headers.get("X-Mockdock-Variant") or next(
                        iter(query.get("__variant", [])), None
                    )
                explicit_variant = self.headers.get("X-Mockdock-Variant") or next(
                    iter(query.get("__variant", [])), None
                ) or next(iter(query.get("__mockdock_variant", [])), None)
                explicit_scenario = self.headers.get("X-Mockdock-Scenario") or next(
                    iter(query.get("__scenario", [])), None
                )
                ordered_variant = None
                ordered_playback_state = None
                if (
                    not route.get("har_imported")
                    and not explicit_variant
                    and not explicit_scenario
                ):
                    with playback_lock:
                        ordered_variant = playback_store.next_variant_id(route_id(route))
                        if ordered_variant is not None:
                            ordered_playback_state = playback_store.get(route_id(route))
                            response = variant_store.response(route_id(route), ordered_variant)
                            if response["id"] != ordered_variant:
                                with request_log_lock:
                                    logged_request = next(
                                        (
                                            entry
                                            for entry in request_log
                                            if entry["id"] == logged_request_id
                                        ),
                                        None,
                                    )
                                    if logged_request is not None:
                                        logged_request["status"] = 500
                                self._send_json(
                                    {
                                        "error": (
                                            "顺序播放引用的响应变体不存在或已停用："
                                            + ordered_variant
                                        )
                                    },
                                    500,
                                )
                                return
                            response["match_source"] = "sequence"
                if ordered_variant is None:
                    response = self._response(
                        route,
                        selected,
                        request_query=query,
                        request_body=request_body,
                        request_method=method,
                    )
                response["body"] = stateful_store.apply(
                    route_id(route), request_body, response["body"]
                )
                response = self._apply_response_template(
                    route, response, path, query, request_body
                )
                response_headers = dict(response.get("headers", {}))
                reserved_match_headers = {
                    "x-mockdock-matched-rule",
                    "x-mockdock-matched-rule-id",
                    "x-mockdock-match-source",
                }
                response_headers = {
                    name: value
                    for name, value in response_headers.items()
                    if name.lower() not in reserved_match_headers
                }
                response_name = str(response.get("name", response.get("id", "响应")))
                response_id = str(response.get("id", ""))
                response_headers["X-Mockdock-Response-Name"] = quote(response_name, safe="")
                response_headers["X-Mockdock-Scenario-Name"] = quote(response_name, safe="")
                response_headers["X-Mockdock-Scenario-Id"] = quote(response_id, safe="")
                matched_rule = response.pop("matched_rule", None)
                if matched_rule is not None:
                    response_headers["X-Mockdock-Matched-Rule"] = quote(
                        str(matched_rule.get("name", matched_rule.get("id", "规则"))),
                        safe="",
                    )
                    response_headers["X-Mockdock-Matched-Rule-Id"] = quote(
                        str(matched_rule["id"]), safe=""
                    )
                response_headers["X-Mockdock-Match-Source"] = response.get(
                    "match_source", "default"
                )
                with request_log_lock:
                    logged_request = next(
                        (entry for entry in request_log if entry["id"] == logged_request_id),
                        None,
                    )
                    if logged_request is not None:
                        logged_request["status"] = response["status"]
                        logged_request["response"] = {
                            "id": response_id,
                            "name": response_name,
                        }
                        logged_request["matched_rule"] = (
                            {
                                "id": matched_rule["id"],
                                "name": matched_rule["name"],
                                "conditions": _redact_rule_conditions(
                                    matched_rule["conditions"]
                                ),
                            }
                            if matched_rule is not None
                            else None
                        )
                        if ordered_playback_state is not None:
                            logged_request.update(
                                {
                                    "response_variant_id": response_id,
                                    "ordered_playback_step": ordered_playback_state[
                                        "current_step"
                                    ],
                                    "ordered_playback_step_total": len(
                                        ordered_playback_state["steps"]
                                    ),
                                    "ordered_playback_request_in_step": ordered_playback_state[
                                        "requests_in_step"
                                    ],
                                    "ordered_playback_mode": ordered_playback_state[
                                        "mode"
                                    ],
                                }
                            )
                response["headers"] = response_headers
                with route_delays_lock:
                    route_delay_ms = route_delays.get(route_id(route), 0)
                total_latency_ms = response.get("latency_ms", 0) + route_delay_ms
                if total_latency_ms:
                    time.sleep(total_latency_ms / 1000)
                playground.dispatch(
                    {
                        "method": method,
                        "path": self.path,
                        "headers": dict(self.headers.items()),
                        "body": request_body,
                    },
                    response,
                )
                elapsed_ms = round((time.perf_counter() - request_started) * 1000)
                response_headers = {
                    name: value
                    for name, value in response_headers.items()
                    if name.lower() != "x-mockdock-response-time-ms"
                }
                response_headers["X-Mockdock-Response-Time-Ms"] = str(elapsed_ms)
                response["headers"] = response_headers
                response_body_type = response.get("body_type", "json")
                if response_body_type != "text":
                    response_body_type = "json"
                response_body = response["body"]
                response_body_exists = (
                    method != "HEAD"
                    and response["status"] not in {204, 205, 304}
                    and bool(
                        response_body.encode("utf-8")
                        if response_body_type == "text"
                        else _json_bytes(response_body)
                    )
                )
                snapshot_body_type = (
                    response_body_type if response_body_exists else "none"
                )
                safe_response_body = redact_replay_body(
                    response_body if response_body_exists else None,
                    snapshot_body_type,
                    response_headers,
                )
                with request_log_lock:
                    logged_request = next(
                        (entry for entry in request_log if entry["id"] == logged_request_id),
                        None,
                    )
                    if logged_request is not None:
                        logged_response = logged_request.get("response_details")
                        if isinstance(logged_response, dict):
                            logged_response.update(
                                {
                                    "status": response["status"],
                                    "headers": _redact_curl_example(response_headers),
                                    "body": safe_response_body,
                                    "body_type": snapshot_body_type,
                                    "body_exists": response_body_exists,
                                }
                            )
                        else:
                            logged_request["response_details"] = {
                                "status": response["status"],
                                "headers": _redact_curl_example(response_headers),
                                "body": safe_response_body,
                                "body_type": snapshot_body_type,
                                "body_exists": response_body_exists,
                            }
                self._send_mock_response(
                    response["body"],
                    response["status"],
                    response["headers"],
                    response.get("body_type", "json"),
                )
            else:
                matching_path = [
                    item for item in routes if item["pattern"].fullmatch(path)
                ]
                if matching_path:
                    query_mismatch = any(
                        item["method"] == method and item.get("har_imported")
                        for item in matching_path
                    )
                    if query_mismatch:
                        matching_route = next(
                            item
                            for item in matching_path
                            if item["method"] == method and item.get("har_imported")
                        )
                        request_body = self._request_body()
                        self._record_request(
                            method, path, matching_route, query, request_body, 404
                        )
                        self._send_json({"error": "未找到匹配查询参数的模拟路由", "path": path}, 404)
                        return
                    allowed = sorted({item["method"] for item in matching_path})
                    request_body = self._request_body()
                    self._record_request(
                        method, path, matching_path[0], query, request_body, 405
                    )
                    self._send_json({"error": "请求方法不受支持", "allowed": allowed}, 405)
                else:
                    self._send_json({"error": "未找到模拟路由", "path": path}, 404)

        def do_GET(self) -> None:
            self._dispatch("GET")

        def do_POST(self) -> None:
            self._dispatch("POST")

        def do_PUT(self) -> None:
            self._dispatch("PUT")

        def do_PATCH(self) -> None:
            self._dispatch("PATCH")

        def do_DELETE(self) -> None:
            self._dispatch("DELETE")

        def do_OPTIONS(self) -> None:
            self._dispatch("OPTIONS")

        def do_HEAD(self) -> None:
            self._dispatch("HEAD")

        def do_TRACE(self) -> None:
            self._dispatch("TRACE")

    return MockHandler


def create_server(
    spec_path: str | Path,
    host: str = "127.0.0.1",
    port: int = 0,
    global_scenario: str | None = None,
    har_store_path: str | Path | None = None,
    sequence_store_path: str | Path | None = None,
    acceptance_store_path: str | Path | None = None,
) -> ThreadingHTTPServer:
    """Create a server instance for embedding or end-to-end checks."""
    document, routes = _load_routes(Path(spec_path).expanduser())
    expanded_spec_path = Path(spec_path).expanduser()
    variants_path = expanded_spec_path.with_suffix(".response-variants.json")
    return ThreadingHTTPServer(
        (host, port),
        _handler(
            routes,
            document,
            global_scenario,
            Path(har_store_path).expanduser() if har_store_path is not None else None,
            variants_path,
            Path(sequence_store_path).expanduser()
            if sequence_store_path is not None
            else expanded_spec_path.with_suffix(".scenario-sequences.json"),
            expanded_spec_path.with_suffix(".curl-routes.json"),
            expanded_spec_path.with_suffix(".webhook-capture.json"),
            expanded_spec_path.with_suffix(".openapi-import.json"),
            Path(acceptance_store_path).expanduser()
            if acceptance_store_path is not None
            else expanded_spec_path.with_suffix(".acceptance-cases.json"),
        ),
    )


def make_server(
    document: dict[str, Any],
    host: str = "127.0.0.1",
    port: int = 8000,
    global_scenario: str | None = None,
    har_store_path: str | Path | None = None,
    spec_path: str | Path | None = None,
    sequence_store_path: str | Path | None = None,
    acceptance_store_path: str | Path | None = None,
) -> ThreadingHTTPServer:
    """Create a server from a loaded OpenAPI document."""
    routes = _build_routes(document)
    sequence_path = Path(sequence_store_path).expanduser() if sequence_store_path else None
    if sequence_path is None and spec_path is not None:
        sequence_path = Path(spec_path).expanduser().with_suffix(".scenario-sequences.json")
    acceptance_path = (
        Path(acceptance_store_path).expanduser()
        if acceptance_store_path is not None
        else Path(spec_path).expanduser().with_suffix(".acceptance-cases.json")
        if spec_path is not None
        else None
    )
    return ThreadingHTTPServer(
        (host, port),
        _handler(
            routes,
            document,
            global_scenario,
            Path(har_store_path).expanduser() if har_store_path is not None else None,
            Path(spec_path).expanduser().with_suffix(".response-variants.json")
            if spec_path is not None
            else None,
            sequence_path,
            Path(spec_path).expanduser().with_suffix(".curl-routes.json")
            if spec_path is not None
            else None,
            Path(spec_path).expanduser().with_suffix(".webhook-capture.json")
            if spec_path is not None
            else None,
            Path(spec_path).expanduser().with_suffix(".openapi-import.json")
            if spec_path is not None
            else None,
            acceptance_path,
        ),
    )


def main(argv: list[str] | None = None) -> int:
    from mockdock.cli import main as cli_main

    return cli_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
