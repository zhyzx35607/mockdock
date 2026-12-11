"""读取 HAR 1.2 中可导入的 HTTP JSON 响应。"""

from __future__ import annotations

import base64
import binascii
import json
import re
from typing import Any
from urllib.parse import parse_qsl, urlsplit


SUPPORTED_METHODS = {
    "GET",
    "POST",
    "PUT",
    "PATCH",
    "DELETE",
    "OPTIONS",
    "HEAD",
    "TRACE",
}


def _content_type(content: Any, response: Any) -> str:
    headers = response.get("headers", []) if isinstance(response, dict) else []
    if isinstance(headers, list):
        for header in headers:
            if (
                isinstance(header, dict)
                and str(header.get("name", "")).lower() == "content-type"
                and isinstance(header.get("value"), str)
            ):
                return header["value"].strip()
    if isinstance(content, dict) and isinstance(content.get("mimeType"), str):
        if content["mimeType"].strip():
            return content["mimeType"].strip()
    return ""


def _is_json_content_type(content_type: str) -> bool:
    media_type = content_type.split(";", 1)[0].strip().lower()
    return media_type == "application/json" or media_type.endswith("+json")


def _read_body(content: Any) -> tuple[bool, str | None, str | None]:
    if not isinstance(content, dict) or not isinstance(content.get("text"), str):
        return False, None, None

    text = content["text"]
    if str(content.get("encoding", "")).lower() != "base64":
        return (bool(text), text if text else None, None)

    try:
        decoded = base64.b64decode(text, validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return True, None, "HAR 中的响应体无法按 UTF-8 Base64 解码"
    return (bool(decoded), decoded if decoded else None, None)


def _preview(value: Any, limit: int = 480) -> str:
    rendered = json.dumps(value, ensure_ascii=False, indent=2)
    if len(rendered) <= limit:
        return rendered
    return rendered[: limit - 1].rstrip() + "…"


def _json_body(text: str) -> Any:
    def reject_nonstandard_constant(value: str) -> None:
        raise ValueError(f"非标准 JSON 常量：{value}")

    return json.loads(text, parse_constant=reject_nonstandard_constant)


def parse_har(har: Any) -> list[dict[str, Any]]:
    """解析 HAR 1.2，返回 HTTP 条目及其可导入状态。

    JSON 响应会解析为 JSON 值，其他 UTF-8 响应作为文本保存。条目中仅包含
    请求方法、路径、查询参数和响应正文，不会返回 HAR 中的请求或响应头。
    """
    if not isinstance(har, dict):
        raise ValueError("HAR 内容必须是 JSON 对象")
    log = har.get("log")
    if not isinstance(log, dict) or str(log.get("version", "")) != "1.2":
        raise ValueError("文件不是有效的 HAR 1.2 文档")
    entries = log.get("entries")
    if not isinstance(entries, list):
        raise ValueError("HAR 1.2 文档缺少 entries 列表")

    candidates: list[dict[str, Any]] = []
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            continue
        request = entry.get("request")
        response = entry.get("response")
        if not isinstance(request, dict):
            continue
        method = str(request.get("method", "")).strip().upper()
        request_url = request.get("url")
        if not method or not isinstance(request_url, str):
            continue
        try:
            parsed_url = urlsplit(request_url)
        except ValueError:
            continue
        if parsed_url.scheme.lower() not in {"http", "https"} or not parsed_url.netloc:
            continue

        query: dict[str, list[str]] = {}
        for name, value in parse_qsl(parsed_url.query, keep_blank_values=True):
            query.setdefault(name, []).append(value)

        if not isinstance(response, dict):
            response = {}
        content = response.get("content")
        content_type = _content_type(content, response)
        has_response_body, body_text, decode_error = _read_body(content)
        status_value = response.get("status")
        status = status_value if isinstance(status_value, int) and not isinstance(status_value, bool) else 0
        is_json = _is_json_content_type(content_type)
        response_body: Any = None
        body_type = "json" if is_json else "text"
        reason = ""

        if method not in SUPPORTED_METHODS:
            reason = "本地模拟服务暂不支持此 HTTP 方法"
        elif not has_response_body:
            reason = "HAR 未包含完整响应体，无法生成可回放路由"
        elif not 200 <= status <= 599:
            reason = "HAR 中的 HTTP 状态码无效"
        elif decode_error:
            reason = decode_error
        elif not content_type:
            reason = "HAR 未包含响应 Content-Type"
        elif "\r" in content_type or "\n" in content_type:
            reason = "响应 Content-Type 包含无效换行"
        else:
            if is_json:
                try:
                    response_body = _json_body(body_text or "")
                except (json.JSONDecodeError, ValueError):
                    body_type = "text"
                    response_body = body_text
            else:
                response_body = body_text

        selectable = is_json and not reason
        if body_type == "text" and has_response_body and not reason:
            selectable = True

        candidates.append(
            {
                "index": index,
                "method": method,
                "path": parsed_url.path or "/",
                "query": query,
                "status": status,
                "content_type": content_type,
                "response_body": response_body,
                "response_preview": _preview(response_body),
                "body_type": body_type,
                "has_response_body": has_response_body,
                "is_json": is_json,
                "selectable": selectable,
                "reason": reason,
            }
        )

    return candidates


def build_route(entry: dict[str, Any]) -> dict[str, Any]:
    """将可导入条目转换为 Mockdock 使用的路由配置。"""
    if not isinstance(entry, dict) or not entry.get("selectable"):
        raise ValueError("HAR 条目缺少可回放的响应正文")

    path = str(entry["path"])
    parts = re.split(r"(\{[^/{}]+\})", path)
    pattern = "".join(
        r"[^/]+" if part.startswith("{") and part.endswith("}") else re.escape(part)
        for part in parts
    )
    query = entry.get("query", {})
    normalized_query = {
        str(name): [str(value) for value in (values if isinstance(values, list) else [values])]
        for name, values in query.items()
    } if isinstance(query, dict) else {}
    response_headers = {"Content-Type": str(entry["content_type"])}
    body = entry["response_body"]
    return {
        "method": str(entry["method"]).upper(),
        "path": path,
        "summary": "HAR 导入路由",
        "request_example": {},
        "response_example": body,
        "response_preview": json.dumps(body, ensure_ascii=False, separators=(",", ":")),
        "status": int(entry["status"]),
        "pattern": re.compile("^" + pattern + "/?$"),
        "operation": {},
        "query_params": normalized_query,
        "response_headers": response_headers,
        "body_type": entry["body_type"],
        "har_imported": True,
    }


def build_response_variant(entry: dict[str, Any]) -> dict[str, Any]:
    """将可导入条目转换为现有响应变体 API 可保存的数据。"""
    if not isinstance(entry, dict) or not entry.get("selectable"):
        raise ValueError("HAR 条目缺少可回放的响应正文")
    return {
        "id": "har-import",
        "name": "HAR 导入响应",
        "description": "从浏览器 HAR 导入",
        "status": int(entry["status"]),
        "headers": {"Content-Type": str(entry["content_type"])},
        "body": entry["response_body"],
        "latency_ms": 0,
        "enabled": True,
        "body_type": entry["body_type"],
    }


__all__ = ["build_response_variant", "build_route", "parse_har"]
