"""Resolve named mock responses declared on OpenAPI operations."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

SCENARIOS_EXTENSION = "x-mockdock-scenarios"


@dataclass(frozen=True)
class Scenario:
    """An HTTP response selected for one OpenAPI operation."""

    name: str
    description: str
    status: int
    headers: dict[str, str]
    body: Any
    is_openapi_default: bool = False


def list_scenarios(
    operation: Mapping[str, Any],
    default_response: Mapping[str, Any] | None = None,
) -> list[Scenario]:
    """Return configured scenarios and a compatible OpenAPI default when needed.

    ``default_response`` lets the HTTP server supply its already-resolved OpenAPI
    response. That matters for ``$ref`` responses, which cannot be resolved from
    an operation alone.
    """
    extension = operation.get(SCENARIOS_EXTENSION)
    configured = extension.get("scenarios") if isinstance(extension, Mapping) else None
    if not isinstance(configured, Mapping) or not configured:
        return [_default_scenario(operation, default_response)]

    if isinstance(default_response, Mapping):
        base_status = _http_status(default_response.get("status")) or 200
        base_body = default_response.get("body", {})
    else:
        base_status, base_body = _example_response(operation)

    scenarios: list[Scenario] = []
    for name, definition in configured.items():
        if not isinstance(definition, Mapping):
            continue
        name = str(name)
        if not name:
            continue
        status = _http_status(definition["status"]) if "status" in definition else base_status
        if status is None:
            continue
        headers = definition.get("headers", {})
        if not isinstance(headers, Mapping):
            headers = {}
        scenarios.append(
            Scenario(
                name,
                str(definition.get("description", "")),
                status,
                {str(key): str(value) for key, value in headers.items()},
                definition["body"] if "body" in definition else base_body,
            )
        )
    if not scenarios:
        return [_default_scenario(operation, default_response)]

    default_name = extension.get("default") if isinstance(extension, Mapping) else None
    if default_name is not None and str(default_name) in {item.name for item in scenarios}:
        return scenarios
    fallback_name = _unique_openapi_default_name({item.name for item in scenarios})
    scenarios.append(_default_scenario(operation, default_response, fallback_name))
    return scenarios


def resolve_scenario(
    operation: Mapping[str, Any],
    selected_name: str | None = None,
    global_default: str | None = None,
    default_response: Mapping[str, Any] | None = None,
) -> Scenario:
    """Resolve request selection, global default, operation default, then OpenAPI default."""
    scenarios = list_scenarios(operation, default_response)
    by_name = {scenario.name: scenario for scenario in scenarios}
    extension = operation.get(SCENARIOS_EXTENSION)
    operation_default = extension.get("default") if isinstance(extension, Mapping) else None
    for default_name in (selected_name, global_default, operation_default):
        if default_name is not None and str(default_name) in by_name:
            return by_name[str(default_name)]
    openapi_default = next((scenario for scenario in scenarios if scenario.is_openapi_default), None)
    if openapi_default is not None:
        return openapi_default
    if "default" in by_name:
        return by_name["default"]
    return scenarios[0]


def resolve_response(
    operation: Mapping[str, Any],
    selected: str | None = None,
    global_scenario: str | None = None,
    default_response: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return the selected response as a plain mapping for HTTP handlers."""
    scenario = resolve_scenario(operation, selected, global_scenario, default_response)
    return {
        "name": scenario.name,
        "status": scenario.status,
        "headers": scenario.headers,
        "body": scenario.body,
    }


def _http_status(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        status = value
    elif isinstance(value, str) and value.isdigit():
        status = int(value)
    else:
        return None
    return status if 100 <= status <= 599 else None


def _unique_openapi_default_name(used_names: set[str]) -> str:
    """Pick a stable selection key without shadowing any configured scenario."""
    candidate = "default"
    if candidate not in used_names:
        return candidate
    candidate = "openapi-default"
    suffix = 2
    while candidate in used_names:
        candidate = f"openapi-default-{suffix}"
        suffix += 1
    return candidate


def _default_scenario(
    operation: Mapping[str, Any],
    response: Mapping[str, Any] | None = None,
    name: str = "default",
) -> Scenario:
    """Build the old OpenAPI response used when no valid scenario default exists."""
    if isinstance(response, Mapping):
        status = _http_status(response.get("status")) or 200
        headers = response.get("headers", {})
        body = response.get("body", {})
    else:
        status, body = _example_response(operation)
        headers = {}
    if not isinstance(headers, Mapping):
        headers = {}
    return Scenario(
        name,
        "OpenAPI 默认响应",
        status,
        {str(key): str(value) for key, value in headers.items()},
        body,
        True,
    )


def _example_response(operation: Mapping[str, Any]) -> tuple[int, Any]:
    responses = operation.get("responses")
    if not isinstance(responses, Mapping):
        return 200, {}

    response_entry = next(
        (
            (code, response)
            for preferred in ("200", "201", "202", "default")
            for code, response in responses.items()
            if str(code) == preferred and isinstance(response, Mapping)
        ),
        None,
    )
    if response_entry is None:
        response_entry = next(
            ((code, response) for code, response in responses.items() if isinstance(response, Mapping)),
            None,
        )
    if response_entry is None:
        return 200, {}

    code, response = response_entry
    status = int(code) if str(code).isdigit() and 100 <= int(code) <= 599 else 200
    content = response.get("content")
    if isinstance(content, Mapping):
        for media in content.values():
            if not isinstance(media, Mapping):
                continue
            if "example" in media:
                return status, media["example"]
            examples = media.get("examples")
            if isinstance(examples, Mapping) and examples:
                example = next(iter(examples.values()))
                if isinstance(example, Mapping) and "value" in example:
                    return status, example["value"]
            schema = media.get("schema")
            if isinstance(schema, Mapping):
                return status, _sample_schema(schema)
    return status, {}


def _sample_schema(schema: Mapping[str, Any]) -> Any:
    if "example" in schema:
        return schema["example"]
    if "default" in schema:
        return schema["default"]
    if isinstance(schema.get("enum"), list) and schema["enum"]:
        return schema["enum"][0]

    kind = schema.get("type")
    if kind == "object" or isinstance(schema.get("properties"), Mapping):
        properties = schema.get("properties", {})
        if isinstance(properties, Mapping):
            return {name: _sample_schema(value) for name, value in properties.items() if isinstance(value, Mapping)}
        return {}
    if kind == "array":
        item = schema.get("items", {})
        return [_sample_schema(item)] if isinstance(item, Mapping) else []
    return {"string": "string", "integer": 0, "number": 0, "boolean": True}.get(kind)
