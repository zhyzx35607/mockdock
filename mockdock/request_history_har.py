"""Export recorded requests as a redacted HAR 1.2 document."""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime, timezone
from http import HTTPStatus
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit

from mockdock.redaction import REDACTED_VALUE, is_sensitive_name, redact_sensitive_fields
from mockdock.request_history_replay import redact_replay_body


def _header_items(value: Any) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    if isinstance(value, Mapping):
        pairs = value.items()
    elif isinstance(value, list):
        pairs = (
            (item.get("name"), item.get("value"))
            for item in value
            if isinstance(item, Mapping)
        )
    else:
        return items

    for name, header_value in pairs:
        if not isinstance(name, str):
            continue
        values = header_value if isinstance(header_value, list) else [header_value]
        for item in values:
            if item is not None:
                value = REDACTED_VALUE if is_sensitive_name(name) else str(item)
                items.append({"name": name, "value": value})
    return items


def _header_value(headers: list[dict[str, str]], name: str) -> str:
    return next(
        (header["value"] for header in headers if header["name"].lower() == name),
        "",
    )


def _query_pairs(query: Any) -> list[tuple[str, str]]:
    if not isinstance(query, Mapping):
        return []

    pairs: list[tuple[str, str]] = []
    for name, raw_values in query.items():
        name = str(name)
        if is_sensitive_name(name):
            pairs.append((name, REDACTED_VALUE))
            continue
        values = raw_values if isinstance(raw_values, list) else [raw_values]
        for value in values:
            if value is not None:
                pairs.append((name, str(value)))
    return pairs


def _redact_query_pairs(pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    safe_pairs: list[tuple[str, str]] = []
    redacted_names: set[str] = set()
    for name, value in pairs:
        if is_sensitive_name(name):
            if name in redacted_names:
                continue
            safe_pairs.append((name, REDACTED_VALUE))
            redacted_names.add(name)
        else:
            safe_pairs.append((name, value))
    return safe_pairs


def _body_type(body: Any, body_type: Any) -> str:
    if isinstance(body_type, str) and body_type in {"json", "text", "none"}:
        return body_type
    if body is None:
        return "none"
    if isinstance(body, (dict, list, bool, int, float)):
        return "json"
    return "text"


def _body_text(body: Any, body_type: Any, headers: list[dict[str, str]]) -> str | None:
    if body_type == "none":
        return None
    body_type = _body_type(body, body_type)
    if body_type == "none":
        return None

    if body_type == "text":
        if not isinstance(body, str):
            return None
        safe_body = redact_replay_body(body, "text", {
            header["name"]: header["value"] for header in headers
        })
        return safe_body if isinstance(safe_body, str) else None

    safe_body = redact_replay_body(body, "json")
    try:
        return json.dumps(safe_body, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError, OverflowError):
        return json.dumps(str(safe_body), ensure_ascii=False)


def _cookies(headers: list[dict[str, str]], header_name: str) -> list[dict[str, str]]:
    """Return cookie pairs where the already-redacted header still exposes them."""
    raw_cookie = _header_value(headers, header_name)
    if not raw_cookie or raw_cookie == "[已脱敏]":
        return []

    cookies: list[dict[str, str]] = []
    for part in raw_cookie.split(";", 1) if header_name == "set-cookie" else raw_cookie.split(";"):
        name, separator, value = part.strip().partition("=")
        if separator and name:
            cookies.append({"name": name, "value": value})
    return cookies


def _timestamp(value: Any) -> str:
    if isinstance(value, str) and value:
        return value
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _status_text(status: int) -> str:
    try:
        return HTTPStatus(status).phrase
    except ValueError:
        return ""


def _entry(record: Mapping[str, Any], base_url: str) -> dict[str, Any]:
    safe_record = redact_sensitive_fields(record)
    request_headers = _header_items(safe_record.get("headers"))
    raw_path = safe_record.get("path")
    path = raw_path if isinstance(raw_path, str) and raw_path else "/"
    parsed_path = urlsplit(path)
    request_path = parsed_path.path or "/"
    query_pairs = _query_pairs(record.get("query"))
    if not query_pairs and parsed_path.query:
        query_pairs = _redact_query_pairs(
            parse_qsl(parsed_path.query, keep_blank_values=True)
        )

    query_string = [
        {"name": name, "value": value}
        for name, value in query_pairs
    ]
    query_text = urlencode(query_pairs)
    url = base_url.rstrip("/") + (request_path if request_path.startswith("/") else "/" + request_path)
    if query_text:
        url += "?" + query_text

    request_content_type = _header_value(request_headers, "content-type")
    request_body = safe_record.get("body")
    request_body_type = _body_type(request_body, safe_record.get("body_type"))
    post_data: dict[str, Any] | None = None
    if request_body_type in {"json", "text"} and (
        request_body is not None or request_body_type == "json"
    ):
        request_mime_type = request_content_type or (
            "application/json" if request_body_type == "json" else "text/plain"
        )
        post_data = {
            "mimeType": request_mime_type,
            "text": _body_text(request_body, request_body_type, request_headers),
        }

    response_value = safe_record.get("response_details")
    response = response_value if isinstance(response_value, Mapping) else {}
    response_headers = _header_items(response.get("headers"))
    response_content_type = _header_value(response_headers, "content-type")
    response_body = response.get("body")
    response_body_type = _body_type(response_body, response.get("body_type"))
    response_has_body = response.get("body_exists") is True or (
        "body_exists" not in response and response_body is not None
    )
    response_text = (
        _body_text(response_body, response_body_type, response_headers)
        if response_has_body
        else None
    )
    response_mime_type = response_content_type or {
        "json": "application/json",
        "text": "text/plain",
    }.get(response_body_type, "")
    raw_status = response.get("status", safe_record.get("status", 0))
    try:
        status = int(raw_status)
    except (TypeError, ValueError, OverflowError):
        status = 0

    request: dict[str, Any] = {
        "method": str(safe_record.get("method", "GET")).upper(),
        "url": url,
        "httpVersion": "",
        "cookies": _cookies(request_headers, "cookie"),
        "headers": request_headers,
        "queryString": query_string,
        "headersSize": -1,
        "bodySize": -1,
    }
    if post_data is not None:
        request["postData"] = post_data

    response_entry = {
        "status": status,
        "statusText": _status_text(status),
        "httpVersion": "",
        "cookies": _cookies(response_headers, "set-cookie"),
        "headers": response_headers,
        "content": {
            "size": -1,
            "mimeType": response_mime_type,
            **({"text": response_text} if response_text is not None else {}),
        },
        "redirectURL": "",
        "headersSize": -1,
        "bodySize": -1,
    }
    return {
        "startedDateTime": _timestamp(safe_record.get("timestamp")),
        "time": -1,
        "request": request,
        "response": response_entry,
        "cache": {},
        "timings": {
            "blocked": -1,
            "dns": -1,
            "connect": -1,
            "send": -1,
            "wait": -1,
            "receive": -1,
            "ssl": -1,
        },
    }


def request_history_to_har(
    records: list[dict[str, Any]], base_url: str
) -> dict[str, Any]:
    """Convert request-history records to a HAR 1.2 document.

    Request-history rows are copied and recursively redacted at this export
    boundary so the conversion never changes records owned by the caller.
    """
    entries = [
        _entry(record, base_url)
        for record in records
        if isinstance(record, Mapping)
    ]
    return {
        "log": {
            "version": "1.2",
            "creator": {"name": "Mockdock", "version": "0.1.0"},
            "pages": [],
            "entries": entries,
        }
    }
