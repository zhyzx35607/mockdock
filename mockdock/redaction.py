"""Redact sensitive request values before showing or storing them."""

from __future__ import annotations

import json
import re
from typing import Any


REDACTED_VALUE = "[已脱敏]"
HIDDEN_BODY = "[非 JSON 请求体已隐藏]"

_SENSITIVE_NAME = re.compile(
    r"(?:^|[^a-z0-9])(?:auth|authorization|authentication|token|secret|password|passwd|credential|api[-_]?key|access[-_]?key|cookie|session|signature|private[-_]?key)(?:$|[^a-z0-9])",
    re.IGNORECASE,
)


def is_sensitive_name(value: Any) -> bool:
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(value))
    return bool(_SENSITIVE_NAME.search(name))


def redact_sensitive_fields(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: REDACTED_VALUE if is_sensitive_name(key) else redact_sensitive_fields(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact_sensitive_fields(item) for item in value]
    return value


def redact_request_body(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return redact_sensitive_fields(value)
    if isinstance(value, str) and value:
        return HIDDEN_BODY
    return value


def redact_raw_body(value: str) -> str:
    if not value:
        return ""
    try:
        body = json.loads(value)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return HIDDEN_BODY
    return json.dumps(redact_request_body(body), ensure_ascii=False)
