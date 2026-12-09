"""读取 HAR 1.2 中可导入的 HTTP JSON 响应。"""

from __future__ import annotations

import base64
import binascii
import json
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
    if isinstance(content, dict) and isinstance(content.get("mimeType"), str):
        if content["mimeType"].strip():
            return content["mimeType"].strip()
    headers = response.get("headers", []) if isinstance(response, dict) else []
    if isinstance(headers, list):
        for header in headers:
            if (
                isinstance(header, dict)
                and str(header.get("name", "")).lower() == "content-type"
                and isinstance(header.get("value"), str)
            ):
                return header["value"].strip()
    return ""


def _is_json_content_type(content_type: str) -> bool:
    media_type = content_type.split(";", 1)[0].strip().lower()
    return media_type == "application/json" or media_type.endswith("+json")


def _read_body(content: Any) -> tuple[bool, str | None, str | None]:
    if not isinstance(content, dict) or not isinstance(content.get("text"), str):
        return False, None, None

    text = content["text"]
    if str(content.get("encoding", "")).lower() != "base64":
        return True, text, None

    try:
        decoded = base64.b64decode(text, validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return True, None, "HAR 中的响应体无法按 UTF-8 Base64 解码"
    return True, decoded, None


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

    条目中仅包含请求方法、路径、查询参数和响应 JSON，不会读取或返回
    Cookie、Authorization、Set-Cookie 等请求/响应头。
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
        if not isinstance(request, dict) or not isinstance(response, dict):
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

        content = response.get("content")
        content_type = _content_type(content, response)
        has_response_body, body_text, decode_error = _read_body(content)
        status_value = response.get("status")
        status = status_value if isinstance(status_value, int) and not isinstance(status_value, bool) else 0
        is_json = False
        response_body: Any = None
        reason = ""

        if method not in SUPPORTED_METHODS:
            reason = "本地模拟服务暂不支持此 HTTP 方法"
        elif not has_response_body:
            reason = "HAR 未包含完整响应体，无法生成可回放路由"
        elif not 100 <= status <= 599:
            reason = "HAR 中的 HTTP 状态码无效"
        elif decode_error:
            reason = decode_error
        elif not _is_json_content_type(content_type):
            reason = "响应 Content-Type 不是 JSON"
        else:
            try:
                response_body = _json_body(body_text or "")
            except (json.JSONDecodeError, ValueError):
                reason = "响应体不是有效 JSON"
            else:
                is_json = True

        selectable = is_json and not reason
        if selectable:
            reason = ""

        candidates.append(
            {
                "index": index,
                "method": method,
                "path": parsed_url.path or "/",
                "query": query,
                "status": status,
                "content_type": content_type,
                "response_body": response_body,
                "response_preview": _preview(response_body) if is_json else "",
                "has_response_body": has_response_body,
                "is_json": is_json,
                "selectable": selectable,
                "reason": reason,
            }
        )

    return candidates


__all__ = ["parse_har"]
