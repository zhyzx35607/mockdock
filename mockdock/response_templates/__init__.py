"""Render simple request variables in Mockdock response bodies."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any

_VARIABLE = re.compile(r"\{\{\s*(path|query|json)\.([^\s{}]+)\s*\}\}")


def _lookup(source: Any, name: str) -> tuple[bool, Any]:
    if isinstance(source, Mapping) and name in source:
        return True, source[name]
    value = source
    for part in name.split("."):
        if isinstance(value, Mapping) and part in value:
            value = value[part]
        else:
            return False, None
    return True, value


def _as_text(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if value is True:
        return "true"
    if value is False:
        return "false"
    return str(value)


def render_template(
    value: Any,
    path_params: Mapping[str, Any] | None = None,
    query_params: Mapping[str, Any] | None = None,
    request_json: Any = None,
    *,
    preserve_types: bool = True,
) -> Any:
    """Render ``{{path.name}}``, ``{{query.name}}`` and ``{{json.name}}``.

    Whole-variable strings in JSON bodies keep the referenced value's type.
    Variables embedded in a string are converted to text. Missing variables
    render as a marker that identifies the missing request field.
    """
    query_values = {
        key: value[0] if isinstance(value, list) and value else ""
        if isinstance(value, list)
        else value
        for key, value in (query_params or {}).items()
    }
    sources = {
        "path": path_params or {},
        "query": query_values,
        "json": request_json if request_json is not None else {},
    }

    def substitute(match: re.Match[str], *, typed: bool) -> Any:
        found, resolved = _lookup(sources[match.group(1)], match.group(2))
        if not found:
            return f"[missing request field: {match.group(1)}.{match.group(2)}]"
        return resolved if typed else _as_text(resolved)

    def render(item: Any) -> Any:
        if isinstance(item, str):
            exact = _VARIABLE.fullmatch(item)
            if exact and preserve_types:
                return substitute(exact, typed=True)
            return _VARIABLE.sub(lambda match: substitute(match, typed=False), item)
        if isinstance(item, list):
            return [render(child) for child in item]
        if isinstance(item, dict):
            return {key: render(child) for key, child in item.items()}
        return item

    return render(value)


__all__ = ["render_template"]
