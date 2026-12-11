"""解析 OpenAPI 3 JSON/YAML 文档并生成 Mockdock 路由配置。"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any

from mockdock.request_examples import generate_request_example

HTTP_METHODS = ("get", "post", "put", "patch", "delete", "options", "head", "trace")


def parse_openapi(source: str, filename: str = "OpenAPI 文件") -> dict[str, Any]:
    """将 JSON 或 YAML 文本解析为 OpenAPI 3 文档。"""
    if not isinstance(source, str) or not source.strip():
        raise ValueError("请先选择一个 OpenAPI JSON 或 YAML 文件")

    try:
        document = json.loads(source)
    except json.JSONDecodeError:
        try:
            import yaml

            document = yaml.safe_load(source)
        except ImportError as exc:
            raise ValueError("读取 YAML 需要安装 PyYAML：python -m pip install -r requirements.txt") from exc
        except yaml.YAMLError as exc:
            raise ValueError(f"无法解析 {filename}：请检查 JSON/YAML 格式") from exc

    if not isinstance(document, dict):
        raise ValueError("OpenAPI 文档顶层必须是对象")
    version = str(document.get("openapi", ""))
    if not version.startswith("3."):
        raise ValueError("仅支持 OpenAPI 3.x 文档")
    if not isinstance(document.get("paths"), dict):
        raise ValueError("OpenAPI 文档缺少有效的 paths 定义")
    return document


def build_routes(document: Mapping[str, Any]) -> list[dict[str, Any]]:
    """从已解析文档生成与模拟服务兼容的路由配置。"""
    if not isinstance(document, Mapping) or not isinstance(document.get("paths"), Mapping):
        raise ValueError("OpenAPI 文档缺少有效的 paths 定义")

    routes: list[dict[str, Any]] = []
    for path, path_item in document["paths"].items():
        path_item = _resolve(path_item, document)
        if not isinstance(path, str) or not isinstance(path_item, Mapping):
            continue
        for method, operation in path_item.items():
            operation = _resolve(operation, document)
            if str(method).lower() not in HTTP_METHODS or not isinstance(operation, Mapping):
                continue
            request_examples = generate_request_example(document, path, operation)
            status, response_example = _response_example(operation, document)
            routes.append(
                {
                    "method": str(method).upper(),
                    "path": path,
                    "summary": operation.get("summary") or operation.get("description") or "",
                    "request_example": request_examples.get("body", {}),
                    "request_examples": request_examples,
                    "response_example": response_example,
                    "status": status,
                    "pattern": _route_pattern(path),
                    "operation": dict(operation),
                }
            )
    if not routes:
        raise ValueError("OpenAPI 文档中没有可用的 HTTP 路由")
    return routes


def import_openapi(source: str, filename: str = "OpenAPI 文件") -> dict[str, Any]:
    """解析文档并返回原始定义和可供预览/编辑的路由列表。"""
    document = parse_openapi(source, filename)
    return {"document": document, "routes": build_routes(document)}


def _resolve(value: Any, document: Mapping[str, Any], seen: frozenset[str] = frozenset()) -> Any:
    if not isinstance(value, Mapping):
        return value
    ref = value.get("$ref")
    if not isinstance(ref, str) or not ref.startswith("#/") or ref in seen:
        return value
    target: Any = document
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        target = target.get(part) if isinstance(target, Mapping) else None
    if not isinstance(target, Mapping):
        return value
    resolved = _resolve(target, document, seen | {ref})
    if isinstance(resolved, Mapping):
        return {**resolved, **{key: item for key, item in value.items() if key != "$ref"}}
    return resolved


def _example(value: Any, document: Mapping[str, Any], depth: int = 0) -> Any:
    if depth > 10:
        return None
    value = _resolve(value, document)
    if not isinstance(value, Mapping):
        return {}
    for key in ("example", "default", "const"):
        if key in value:
            return value[key]
    examples = value.get("examples")
    if isinstance(examples, list) and examples:
        return examples[0]
    if isinstance(examples, Mapping) and examples:
        first = _resolve(next(iter(examples.values())), document)
        if isinstance(first, Mapping) and "value" in first:
            return first["value"]
    # Media Objects wrap their schema, while recursive property schemas are
    # already Schema Objects. Handle both forms so nested examples are useful.
    schema = _resolve(value.get("schema", value), document)
    if not isinstance(schema, Mapping):
        return {}
    for key in ("example", "default", "const"):
        if key in schema:
            return schema[key]
    enum = schema.get("enum")
    if isinstance(enum, list) and enum:
        return enum[0]
    all_of = schema.get("allOf")
    if isinstance(all_of, list):
        combined: dict[str, Any] = {}
        for part in all_of:
            sample = _example(part, document, depth + 1)
            if isinstance(sample, Mapping):
                combined.update(sample)
        if combined:
            return combined
    for keyword in ("oneOf", "anyOf"):
        choices = schema.get(keyword)
        if isinstance(choices, list) and choices:
            return _example(choices[0], document, depth + 1)
    kind = schema.get("type")
    if isinstance(kind, list):
        type_names = [item for item in kind if isinstance(item, str)]
        kind = next(
            (name for name in type_names if name != "null"),
            type_names[0] if type_names else None,
        )
    if kind == "object" or isinstance(schema.get("properties"), Mapping):
        return {key: _example(child, document, depth + 1) for key, child in schema.get("properties", {}).items()}
    if kind == "array":
        return [_example(schema.get("items", {}), document, depth + 1)]
    return {"string": "示例值", "integer": 1, "number": 1.0, "boolean": True, "null": None}.get(kind, {})


def _response_example(operation: Mapping[str, Any], document: Mapping[str, Any]) -> tuple[int, Any]:
    responses = operation.get("responses")
    if not isinstance(responses, Mapping) or not responses:
        return 200, {}
    code = next((key for key in ("200", "201", "202", "default") if key in responses), next(iter(responses)))
    response = _resolve(responses[code], document)
    status = int(code) if str(code).isdigit() else 200
    if not isinstance(response, Mapping):
        return status, {}
    content = response.get("content")
    if not isinstance(content, Mapping) or not content:
        return status, {}
    media_type = next((key for key in content if key == "application/json"), next(iter(content)))
    return status, _example(content[media_type], document)


def _route_pattern(path: str) -> re.Pattern[str]:
    parts = re.split(r"(\{[^/{}]+\})", path)
    pattern = "".join(r"[^/]+" if part.startswith("{") and part.endswith("}") else re.escape(part) for part in parts)
    return re.compile("^" + pattern + "/?$")
