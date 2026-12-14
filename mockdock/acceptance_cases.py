from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def validate_cases(cases: Any) -> list[dict[str, Any]]:
    if not isinstance(cases, list):
        raise ValueError("验收用例必须是数组")
    try:
        copied = json.loads(json.dumps(cases, ensure_ascii=False, allow_nan=False))
    except (TypeError, ValueError) as error:
        raise ValueError("验收用例必须只包含有效 JSON 数据") from error

    for index, case in enumerate(copied, start=1):
        prefix = f"第 {index} 个验收用例"
        if not isinstance(case, dict):
            raise ValueError(f"{prefix}必须是对象")
        if not isinstance(case.get("name"), str) or not case["name"].strip():
            raise ValueError(f"{prefix}的 name 必须是非空字符串")
        request = case.get("request")
        if not isinstance(request, dict):
            raise ValueError(f"{prefix}的 request 必须是对象")
        for field in ("method", "path"):
            if not isinstance(request.get(field), str) or not request[field].strip():
                raise ValueError(f"{prefix}的 request.{field} 必须是非空字符串")
        for field in ("query", "headers"):
            if field in request and not isinstance(request[field], dict):
                raise ValueError(f"{prefix}的 request.{field} 必须是对象")
        if isinstance(request.get("query"), dict) and any(
            not isinstance(key, str) for key in request["query"]
        ):
            raise ValueError(f"{prefix}的 request.query 键必须是字符串")
        if isinstance(request.get("headers"), dict) and any(
            not isinstance(key, str) or not isinstance(value, str)
            for key, value in request["headers"].items()
        ):
            raise ValueError(f"{prefix}的 request.headers 键和值必须是字符串")
        expected = case.get("expected")
        if not isinstance(expected, dict):
            raise ValueError(f"{prefix}的 expected 必须是对象")
        status = expected.get("status")
        if isinstance(status, bool) or not isinstance(status, int) or not 100 <= status <= 599:
            raise ValueError(f"{prefix}的 expected.status 必须是 100 到 599 之间的整数")
    return copied


def load_cases(path: str | Path) -> list[dict[str, Any]]:
    case_path = Path(path)
    try:
        cases = json.loads(case_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"无法读取验收用例文件：{case_path}") from error
    return validate_cases(cases)


def save_cases(path: str | Path, cases: Any) -> list[dict[str, Any]]:
    validated = validate_cases(cases)
    case_path = Path(path)
    try:
        case_path.parent.mkdir(parents=True, exist_ok=True)
        case_path.write_text(
            json.dumps(validated, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
    except OSError as error:
        raise ValueError(f"无法保存验收用例文件：{case_path}") from error
    return validated


def _json_equal(expected: Any, actual: Any) -> bool:
    if isinstance(expected, bool) or isinstance(actual, bool):
        return type(expected) is type(actual) and expected == actual
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        return expected == actual
    if isinstance(expected, dict) and isinstance(actual, dict):
        return expected.keys() == actual.keys() and all(
            _json_equal(expected[key], actual[key]) for key in expected
        )
    if isinstance(expected, list) and isinstance(actual, list):
        return len(expected) == len(actual) and all(
            _json_equal(expected_item, actual_item)
            for expected_item, actual_item in zip(expected, actual)
        )
    return type(expected) is type(actual) and expected == actual


def _body_differences(expected: Any, actual: Any, path: str) -> list[dict[str, Any]]:
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return [{"path": path, "expected": expected, "actual": actual}]
        differences = []
        for key, value in expected.items():
            child_path = f"{path}.{key}"
            if key not in actual:
                differences.append({"path": child_path, "expected": value, "actual": None})
            else:
                differences.extend(_body_differences(value, actual[key], child_path))
        return differences
    if not _json_equal(expected, actual):
        return [{"path": path, "expected": expected, "actual": actual}]
    return []


def _response_body(raw: bytes) -> Any:
    if not raw:
        return None
    text = raw.decode("utf-8", errors="replace")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _run_case(base_url: str, case: dict[str, Any]) -> dict[str, Any]:
    case_request = case["request"]
    method = case_request["method"].upper()
    url = f"{base_url.rstrip('/')}/{case_request['path'].lstrip('/')}"
    query = case_request.get("query")
    if query:
        url += ("&" if "?" in url else "?") + urlencode(query, doseq=True)

    headers = dict(case_request.get("headers", {}))
    has_body = "body" in case_request
    body = case_request.get("body")
    data = None
    if has_body:
        data = json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8")
        if not any(key.lower() == "content-type" for key in headers):
            headers["Content-Type"] = "application/json"
    http_request = Request(url, data=data, headers=headers, method=method)
    request_result: dict[str, Any] = {"method": method, "url": url}
    if has_body:
        request_result["body"] = body

    try:
        try:
            response = urlopen(http_request, timeout=10)
        except HTTPError as error:
            response = error
        with response:
            raw = response.read()
            actual = {
                "status": response.status,
                "body": _response_body(raw),
                "headers": dict(response.headers.items()),
            }
    except (URLError, OSError, TimeoutError, ValueError):
        actual = {"status": None, "body": None, "headers": {}}

    expected = case["expected"]
    differences = []
    if expected["status"] != actual["status"]:
        differences.append(
            {"path": "$.status", "expected": expected["status"], "actual": actual["status"]}
        )
    if "body" in expected:
        differences.extend(_body_differences(expected["body"], actual["body"], "$.body"))
    return {
        "name": case["name"],
        "passed": not differences,
        "request": request_result,
        "actual": actual,
        "differences": differences,
    }


def run_cases(base_url: str, cases: Any) -> dict[str, Any]:
    validated = validate_cases(cases)
    results = [_run_case(base_url, case) for case in validated]
    return {"passed": all(result["passed"] for result in results), "results": results}
