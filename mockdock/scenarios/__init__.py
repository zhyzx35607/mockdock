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


def list_scenarios(operation: Mapping[str, Any]) -> list[Scenario]:
    """Return configured scenarios, or a synthesized response for old specs."""
    extension = operation.get(SCENARIOS_EXTENSION)
    configured = extension.get("scenarios") if isinstance(extension, Mapping) else None
    if not isinstance(configured, Mapping) or not configured:
        status, body = _example_response(operation)
        return [Scenario("default", "默认响应", status, {}, body)]

    scenarios: list[Scenario] = []
    for name, definition in configured.items():
        if not isinstance(definition, Mapping):
            continue
        status = definition.get("status", 200)
        if not isinstance(status, int) or not 100 <= status <= 599:
            continue
        headers = definition.get("headers", {})
        if not isinstance(headers, Mapping):
            headers = {}
        scenarios.append(
            Scenario(
                str(name),
                str(definition.get("description", "")),
                status,
                {str(key): str(value) for key, value in headers.items()},
                definition.get("body"),
            )
        )
    if scenarios:
        return scenarios
    status, body = _example_response(operation)
    return [Scenario("default", "默认响应", status, {}, body)]


def resolve_scenario(
    operation: Mapping[str, Any],
    selected_name: str | None = None,
    global_default: str | None = None,
) -> Scenario:
    """Resolve an explicit selection, global default, then operation default."""
    scenarios = list_scenarios(operation)
    by_name = {scenario.name: scenario for scenario in scenarios}
    extension = operation.get(SCENARIOS_EXTENSION)
    operation_default = extension.get("default") if isinstance(extension, Mapping) else None
    for default_name in (selected_name, global_default, operation_default):
        if default_name is not None and str(default_name) in by_name:
            return by_name[str(default_name)]
    return scenarios[0]


def resolve_response(
    operation: Mapping[str, Any],
    selected: str | None = None,
    global_scenario: str | None = None,
) -> dict[str, Any]:
    """Return the selected response as a plain mapping for HTTP handlers."""
    scenario = resolve_scenario(operation, selected, global_scenario)
    return {
        "name": scenario.name,
        "status": scenario.status,
        "headers": scenario.headers,
        "body": scenario.body,
    }


def _example_response(operation: Mapping[str, Any]) -> tuple[int, Any]:
    responses = operation.get("responses")
    if not isinstance(responses, Mapping):
        return 200, {}

    response_entry = next(
        ((code, response) for code, response in responses.items() if str(code).startswith("2") and isinstance(response, Mapping)),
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
