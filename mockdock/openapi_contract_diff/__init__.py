"""比较两个 OpenAPI 文档中的接口契约变化。"""

from __future__ import annotations

from urllib.parse import unquote
from typing import Any


HTTP_METHODS = ("get", "post", "put", "patch", "delete", "head", "options", "trace")


def compare_openapi_documents(
    before: dict[str, Any], after: dict[str, Any]
) -> list[dict[str, Any]]:
    """比较两份已解析的 OpenAPI 文档，返回可展示和导出的变化行。

    每行都包含接口方法和路径、变化类别、变化类型以及变化前后的定义。
    ``status`` 使用 ``added``、``removed``、``changed``，``kind`` 使用
    ``operation``、``parameter``、``request_body`` 或 ``response``。
    """
    old_paths = before.get("paths") or {}
    new_paths = after.get("paths") or {}
    if not isinstance(old_paths, dict) or not isinstance(new_paths, dict):
        raise ValueError("OpenAPI 文档的 paths 必须是对象")

    changes: list[dict[str, Any]] = []
    for path in sorted(set(old_paths) | set(new_paths), key=str):
        old_item = _resolve_refs(old_paths.get(path) or {}, before)
        new_item = _resolve_refs(new_paths.get(path) or {}, after)
        if not isinstance(old_item, dict) or not isinstance(new_item, dict):
            continue

        for method in HTTP_METHODS:
            old_operation = old_item.get(method)
            new_operation = new_item.get(method)
            if old_operation is None and new_operation is None:
                continue
            normalized_method = method.upper()
            if old_operation is None:
                changes.append(_change(
                    normalized_method, str(path), "operation", "added", "接口",
                    None, _resolve_refs(new_operation, after), "新增接口",
                ))
                continue
            if new_operation is None:
                changes.append(_change(
                    normalized_method, str(path), "operation", "removed", "接口",
                    _resolve_refs(old_operation, before), None, "删除接口",
                ))
                continue
            if not isinstance(old_operation, dict) or not isinstance(new_operation, dict):
                resolved_old = _resolve_refs(old_operation, before)
                resolved_new = _resolve_refs(new_operation, after)
                if resolved_old != resolved_new:
                    changes.append(_change(
                        normalized_method, str(path), "operation", "changed", "接口定义",
                        resolved_old, resolved_new, "接口定义变更",
                    ))
                continue

            old_details = _operation_details(old_operation, before)
            new_details = _operation_details(new_operation, after)
            if old_details != new_details:
                changes.append(_change(
                    normalized_method, str(path), "operation", "changed", "接口定义",
                    old_details, new_details, "接口定义变更",
                ))

            _compare_parameters(
                changes, normalized_method, str(path),
                _merged_parameters(old_item.get("parameters"), old_operation.get("parameters"), before),
                _merged_parameters(new_item.get("parameters"), new_operation.get("parameters"), after),
            )
            _compare_single(
                changes, normalized_method, str(path), "request_body", "请求体",
                _resolve_refs(old_operation.get("requestBody"), before),
                _resolve_refs(new_operation.get("requestBody"), after),
            )
            _compare_responses(
                changes, normalized_method, str(path),
                _resolve_refs(old_operation.get("responses"), before),
                _resolve_refs(new_operation.get("responses"), after),
            )

    return changes


def compare_openapi_files(before_path: str, after_path: str) -> list[dict[str, Any]]:
    """读取并比较两份 JSON/YAML OpenAPI 文件。"""
    from mockdock.openapi import load_openapi

    return compare_openapi_documents(load_openapi(before_path), load_openapi(after_path))


def _compare_parameters(
    changes: list[dict[str, Any]], method: str, path: str,
    before: list[Any], after: list[Any],
) -> None:
    old_parameters = {_parameter_key(item): item for item in before}
    new_parameters = {_parameter_key(item): item for item in after}
    for key in sorted(set(old_parameters) | set(new_parameters)):
        old = old_parameters.get(key)
        new = new_parameters.get(key)
        status = "added" if old is None else "removed" if new is None else "changed"
        if status == "changed" and old == new:
            continue
        label = _parameter_label(key)
        summary = {"added": "新增参数", "removed": "删除参数", "changed": "参数变更"}[status]
        changes.append(_change(method, path, "parameter", status, label, old, new, summary))


def _compare_single(
    changes: list[dict[str, Any]], method: str, path: str, kind: str, label: str,
    before: Any, after: Any,
) -> None:
    if before == after:
        return
    status = "added" if before is None else "removed" if after is None else "changed"
    summary = {
        ("request_body", "added"): "新增请求体",
        ("request_body", "removed"): "删除请求体",
        ("request_body", "changed"): "请求体变更",
    }[(kind, status)]
    changes.append(_change(method, path, kind, status, label, before, after, summary))


def _compare_responses(
    changes: list[dict[str, Any]], method: str, path: str,
    before: Any, after: Any,
) -> None:
    old_responses = before if isinstance(before, dict) else {}
    new_responses = after if isinstance(after, dict) else {}
    for code in sorted(set(old_responses) | set(new_responses), key=str):
        old = old_responses.get(code)
        new = new_responses.get(code)
        if old == new:
            continue
        status = "added" if code not in old_responses else "removed" if code not in new_responses else "changed"
        summary = {"added": "新增响应", "removed": "删除响应", "changed": "响应结构变更"}[status]
        changes.append(_change(method, path, "response", status, f"响应 {code}", old, new, summary))


def _merged_parameters(
    path_parameters: Any, operation_parameters: Any, document: dict[str, Any]
) -> list[Any]:
    """合并路径级和操作级参数，操作级同名参数覆盖路径级定义。"""
    merged: dict[tuple[str, str], Any] = {}
    for parameter in (*_as_list(path_parameters), *_as_list(operation_parameters)):
        parameter = _resolve_refs(parameter, document)
        merged[_parameter_key(parameter)] = parameter
    return [merged[key] for key in sorted(merged)]


def _operation_details(operation: dict[str, Any], document: dict[str, Any]) -> dict[str, Any]:
    """返回接口元数据，避免参数和请求/响应变化重复记入接口定义。"""
    return _resolve_refs(
        {
            key: value for key, value in operation.items()
            if key not in {"parameters", "requestBody", "responses"}
        },
        document,
    )


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _resolve_refs(value: Any, document: dict[str, Any], ref_stack: tuple[str, ...] = ()) -> Any:
    """展开文档内 JSON Pointer，递归引用则保留 marker 以保证有限结果。"""
    if isinstance(value, list):
        return [_resolve_refs(item, document, ref_stack) for item in value]
    if not isinstance(value, dict):
        return value

    ref = value.get("$ref")
    if isinstance(ref, str) and ref.startswith("#"):
        target = _json_pointer_target(document, ref)
        if target is not _MISSING:
            if ref in ref_stack:
                resolved: Any = {"$ref": ref}
            else:
                resolved = _resolve_refs(target, document, (*ref_stack, ref))
            siblings = {
                key: _resolve_refs(item, document, ref_stack)
                for key, item in value.items() if key != "$ref"
            }
            if isinstance(resolved, dict):
                return {**resolved, **siblings}
            if siblings:
                return {"$ref": ref, **siblings}
            return resolved

    return {
        key: _resolve_refs(item, document, ref_stack)
        for key, item in value.items()
    }


_MISSING = object()


def _json_pointer_target(document: dict[str, Any], ref: str) -> Any:
    """读取 ``#/...`` 引用指向的节点；无效或外部引用不做展开。"""
    pointer = unquote(ref)
    if pointer == "#":
        return document
    if not pointer.startswith("#/"):
        return _MISSING
    target: Any = document
    for token in pointer[2:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(target, dict):
            if token not in target:
                return _MISSING
            target = target[token]
        elif isinstance(target, list) and token.isdigit():
            index = int(token)
            if index >= len(target):
                return _MISSING
            target = target[index]
        else:
            return _MISSING
    return target


def _parameter_key(parameter: Any) -> tuple[str, str]:
    if isinstance(parameter, dict):
        return str(parameter.get("in", "")), str(parameter.get("name", ""))
    return "", str(parameter)


def _parameter_label(key: tuple[str, str]) -> str:
    location, name = key
    return f"参数 {name}（{location}）" if location else f"参数 {name}"


def _change(
    method: str, path: str, kind: str, status: str, field: str,
    before: Any, after: Any, summary: str,
) -> dict[str, Any]:
    return {
        "method": method,
        "path": path,
        "kind": kind,
        "status": status,
        "field": field,
        "summary": summary,
        "before": before,
        "after": after,
    }


__all__ = ["compare_openapi_documents", "compare_openapi_files"]
