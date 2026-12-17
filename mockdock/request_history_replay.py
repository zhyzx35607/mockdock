"""Validate and prepare edited requests for local history replay."""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Mapping
from typing import Any
from urllib.parse import parse_qsl, unquote, urlencode

from mockdock.redaction import (
    HIDDEN_BODY,
    REDACTED_VALUE,
    is_sensitive_name,
    redact_sensitive_fields,
)


class RequestReplayError(ValueError):
    """Raised when a history replay request contains invalid input."""


_MISSING = object()
_SUPPORTED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD", "TRACE"}
_HTTP_TOKEN = re.compile(r"^[!#$%&'*+.^_`|~0-9A-Za-z-]+$")
_INVALID_PERCENT_ESCAPE = re.compile(r"%(?![0-9A-Fa-f]{2})")
_ENCODED_PATH_SEPARATOR = re.compile(r"%(?:2f|5c)", re.IGNORECASE)
_PERCENT_ESCAPE = re.compile(r"%[0-9A-Fa-f]{2}")
_HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "proxy-connection",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
}
_ALWAYS_FILTERED_HEADERS = _HOP_BY_HOP_HEADERS | {
    "content-length",
    "host",
    "x-mockdock-replay-token",
}
_TEXT_SENSITIVE_LINE = re.compile(
    r"^(?P<prefix>\s*['\"]?(?P<key>[\w.-]+)['\"]?\s*[:=]\s*)(?P<value>[^\r\n]*)$",
    re.MULTILINE,
)
_TEXT_JSON_FIELD = re.compile(
    r'(?P<key>"(?:\\.|[^"\\])*?")(?P<separator>\s*:\s*)'
    r'(?P<value>"(?:\\.|[^"\\])*"|true\b|false\b|null\b|'
    r'-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?)'
)


def _contains_control_characters(value: str) -> bool:
    return any(unicodedata.category(character) == "Cc" for character in value)


def _validate_method(value: Any) -> str:
    if not isinstance(value, str):
        raise RequestReplayError("method 必须是字符串")
    method = value.strip().upper()
    if not method or not _HTTP_TOKEN.fullmatch(method):
        raise RequestReplayError("method 不是有效的 HTTP 方法")
    if method not in _SUPPORTED_METHODS:
        raise RequestReplayError("method 不受支持")
    return method


def _validate_path(value: Any) -> str:
    if not isinstance(value, str) or not value:
        raise RequestReplayError("path 必须是非空相对路径")
    if not value.startswith("/") or value.startswith("//"):
        raise RequestReplayError("path 必须是本地 origin-form 路径")
    if "\\" in value or "?" in value or "#" in value or _contains_control_characters(value):
        raise RequestReplayError("path 包含不允许的字符")
    if _INVALID_PERCENT_ESCAPE.search(value):
        raise RequestReplayError("path 包含无效的百分号转义")

    decoded_path = value
    while True:
        if _ENCODED_PATH_SEPARATOR.search(decoded_path):
            raise RequestReplayError("path 不能包含百分号编码的路径分隔符")
        if "\\" in decoded_path or _contains_control_characters(decoded_path):
            raise RequestReplayError("path 包含不允许的字符")
        if any(segment in {".", ".."} for segment in decoded_path.split("/")):
            raise RequestReplayError("path 不能包含点段")
        if not _PERCENT_ESCAPE.search(decoded_path):
            break
        try:
            decoded_path = unquote(decoded_path, errors="strict")
        except UnicodeDecodeError as error:
            raise RequestReplayError("path 包含无效的百分号转义") from error
    if decoded_path == "/_mockdock" or decoded_path.startswith("/_mockdock/"):
        raise RequestReplayError("不能重放到 Mockdock 管理路径")
    return value


def _normalize_query(value: Any) -> dict[str, list[str]]:
    if not isinstance(value, Mapping):
        raise RequestReplayError("query 必须是 JSON 对象")
    query: dict[str, list[str]] = {}
    for name, values in value.items():
        if not isinstance(name, str):
            raise RequestReplayError("query 参数名必须是字符串")
        if isinstance(values, str):
            query[name] = [values]
        elif isinstance(values, list) and all(isinstance(item, str) for item in values):
            query[name] = list(values)
        else:
            raise RequestReplayError("query 参数值必须是字符串或字符串数组")
    return query


def _normalize_headers(value: Any) -> dict[str, str]:
    if not isinstance(value, Mapping):
        raise RequestReplayError("headers 必须是 JSON 对象")

    connection_tokens: set[str] = set()
    for name, header_value in value.items():
        if isinstance(name, str) and name.lower() == "connection" and isinstance(header_value, str):
            connection_tokens.update(
                token.strip().lower()
                for token in header_value.split(",")
                if token.strip()
            )

    filtered = _ALWAYS_FILTERED_HEADERS | connection_tokens
    normalized: dict[str, str] = {}
    names_by_lower: dict[str, str] = {}
    for name, header_value in value.items():
        if not isinstance(name, str) or not _HTTP_TOKEN.fullmatch(name):
            raise RequestReplayError("请求头名称无效")
        if not isinstance(header_value, str):
            raise RequestReplayError("请求头值必须是字符串")
        lowered = name.lower()
        if lowered in filtered:
            continue
        if any(
            unicodedata.category(character) == "Cc" and character != "\t"
            for character in header_value
        ):
            raise RequestReplayError("请求头值包含不允许的控制字符")
        previous_name = names_by_lower.get(lowered)
        if previous_name is not None:
            del normalized[previous_name]
        normalized[name] = header_value
        names_by_lower[lowered] = name
    return normalized


def _body_type_from_source(source: Mapping[str, Any], body: Any) -> str:
    if body is None:
        source_body_type = source.get("body_type")
        if source_body_type in {"json", "text", "none"}:
            return source_body_type
        return "none"
    if not isinstance(body, str):
        return "json"
    headers = source.get("headers")
    if isinstance(headers, Mapping):
        content_type = next(
            (
                value
                for name, value in headers.items()
                if isinstance(name, str) and name.lower() == "content-type"
            ),
            "",
        )
        if isinstance(content_type, str):
            media_type = content_type.split(";", 1)[0].strip().lower()
            if media_type == "application/json" or media_type.endswith("+json"):
                return "json"
    return "text"


def _encode_body(body: Any, body_type: str) -> bytes:
    if body_type == "none":
        if body is not None:
            raise RequestReplayError("body_type 为 none 时 body 必须为 null")
        return b""
    if body_type == "text":
        if not isinstance(body, str):
            raise RequestReplayError("body_type 为 text 时 body 必须是字符串")
        return body.encode("utf-8")
    try:
        serialized = json.dumps(
            body,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )
    except (TypeError, ValueError, OverflowError) as error:
        raise RequestReplayError("body_type 为 json 时 body 必须是有效 JSON 值") from error
    return serialized.encode("utf-8")


def _redact_embedded_json(body: str) -> str:
    decoder = json.JSONDecoder()
    pieces: list[str] = []
    copy_from = 0
    search_from = 0
    while search_from < len(body):
        object_start = body.find("{", search_from)
        array_start = body.find("[", search_from)
        starts = [position for position in (object_start, array_start) if position >= 0]
        if not starts:
            break
        start = min(starts)
        try:
            parsed, end = decoder.raw_decode(body, start)
        except json.JSONDecodeError:
            search_from = start + 1
            continue

        redacted = redact_sensitive_fields(parsed)
        if redacted != parsed:
            pieces.append(body[copy_from:start])
            pieces.append(json.dumps(redacted, ensure_ascii=False, separators=(",", ":")))
            copy_from = end
            search_from = end
        else:
            search_from = start + 1

    if not pieces:
        return body
    pieces.append(body[copy_from:])
    return "".join(pieces)


def prepare_request_replay(
    source_entry: Mapping[str, Any], edits: Any
) -> dict[str, Any]:
    """Apply validated edits to a safe history row and encode its request body.

    Fields omitted from ``edits`` inherit the corresponding source log value.
    Query values are returned as lists so repeated query parameters survive URL
    construction. The returned ``headers`` omit transport-only and replay-token
    headers that must be regenerated for the internal local request.
    """
    if not isinstance(source_entry, Mapping):
        raise RequestReplayError("历史请求记录无效")
    if not isinstance(edits, Mapping):
        raise RequestReplayError("replay 内容必须是 JSON 对象")

    unexpected_fields = set(edits) - {
        "method",
        "path",
        "query",
        "headers",
        "body",
        "body_type",
    }
    if unexpected_fields:
        raise RequestReplayError("replay 内容包含未知字段")

    method_value = edits.get("method", source_entry.get("method"))
    path_value = edits.get("path", source_entry.get("path"))
    method = _validate_method(method_value)
    path = _validate_path(path_value)

    query_value = edits.get("query", source_entry.get("query", {}))
    headers_value = edits.get("headers", source_entry.get("headers", {}))
    query = _normalize_query(query_value)
    headers = _normalize_headers(headers_value)

    body_was_edited = "body" in edits
    if body_was_edited:
        body = edits["body"]
    else:
        if source_entry.get("body_replayable", True) is False:
            reason = source_entry.get("body_replay_reason")
            if isinstance(reason, str) and reason:
                raise RequestReplayError(reason)
            raise RequestReplayError("原请求体无法安全重放，请提供新的 body")
        body = source_entry.get("body")

    supplied_body_type = edits.get("body_type", _MISSING)
    if supplied_body_type is _MISSING:
        body_type = (
            _body_type_from_source(source_entry, body)
            if not body_was_edited
            else ("text" if isinstance(body, str) else "json")
        )
    else:
        if not isinstance(supplied_body_type, str):
            raise RequestReplayError("body_type 必须是 json 或 text")
        body_type = supplied_body_type.lower()
        if body_type not in {"json", "text", "none"}:
            raise RequestReplayError("body_type 必须是 json、text 或 none")

    return {
        "method": method,
        "path": path,
        "query": query,
        "headers": headers,
        "body": body,
        "body_type": body_type,
        "body_bytes": _encode_body(body, body_type),
    }


def _redact_text_body(body: str, headers: Mapping[str, str]) -> str:
    content_type = next(
        (value for name, value in headers.items() if name.lower() == "content-type"),
        "",
    )
    media_type = content_type.split(";", 1)[0].strip().lower()
    if media_type == "application/x-www-form-urlencoded":
        pairs = parse_qsl(body, keep_blank_values=True)
        safe_pairs = [
            (name, REDACTED_VALUE if is_sensitive_name(name) else value)
            for name, value in pairs
        ]
        return urlencode(safe_pairs)

    try:
        parsed_body = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        pass
    else:
        redacted_body = redact_sensitive_fields(parsed_body)
        if redacted_body != parsed_body:
            return json.dumps(redacted_body, ensure_ascii=False, separators=(",", ":"))

    body = _redact_embedded_json(body)

    def redact_json_field(match: re.Match[str]) -> str:
        try:
            key = json.loads(match.group("key"))
        except json.JSONDecodeError:
            return match.group(0)
        if not is_sensitive_name(key):
            return match.group(0)
        return (
            match.group("key")
            + match.group("separator")
            + json.dumps(REDACTED_VALUE, ensure_ascii=False)
        )

    body = _TEXT_JSON_FIELD.sub(redact_json_field, body)

    def redact_line(match: re.Match[str]) -> str:
        if not is_sensitive_name(match.group("key")):
            return match.group(0)
        return match.group("prefix") + REDACTED_VALUE

    return _TEXT_SENSITIVE_LINE.sub(redact_line, body)


def redact_replay_body(
    body: Any,
    body_type: str,
    headers: Mapping[str, str] | None = None,
) -> Any:
    """Return a safe display value for a JSON, text, or empty replay body."""
    if body_type == "none":
        return None
    if body_type == "json":
        if isinstance(body, str):
            return HIDDEN_BODY if body else body
        return redact_sensitive_fields(body)
    if body_type == "text":
        if not isinstance(body, str):
            return body
        return _redact_text_body(body, headers if isinstance(headers, Mapping) else {})
    raise RequestReplayError("body_type 必须是 json、text 或 none")


def redact_request_replay(request: Mapping[str, Any]) -> dict[str, Any]:
    """Return a display-safe copy of a prepared replay request."""
    if not isinstance(request, Mapping):
        raise RequestReplayError("replay 请求无效")
    safe_request = {
        key: value
        for key, value in request.items()
        if key != "body_bytes"
    }
    safe_request["query"] = redact_sensitive_fields(request.get("query", {}))
    safe_request["headers"] = redact_sensitive_fields(request.get("headers", {}))
    safe_request["body"] = redact_replay_body(
        request.get("body"),
        request.get("body_type"),
        request.get("headers", {})
        if isinstance(request.get("headers", {}), Mapping)
        else {},
    )
    return safe_request
