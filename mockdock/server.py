"""Run a small HTTP mock server from an OpenAPI document."""

from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

import yaml
from mockdock.scenario_sequences import interpolate, validate_sequence

from mockdock.request_examples import generate_request_example
from mockdock.scenarios import resolve_response
from mockdock.webhook import playground

HTTP_METHODS = {"get", "post", "put", "patch", "delete", "options", "head", "trace"}


def _resolve_ref(value: Any, document: dict[str, Any]) -> Any:
    if not isinstance(value, dict):
        return value
    ref = value.get("$ref")
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return value
    target: Any = document
    for segment in ref[2:].split("/"):
        target = target.get(segment.replace("~1", "/").replace("~0", "~"), {}) if isinstance(target, dict) else {}
    if isinstance(target, dict):
        return {**target, **{key: item for key, item in value.items() if key != "$ref"}}
    return target


def _sample(schema: Any, document: dict[str, Any], depth: int = 0) -> Any:
    if depth > 8:
        return None
    schema = _resolve_ref(schema, document)
    if not isinstance(schema, dict):
        return None
    if "example" in schema:
        return schema["example"]
    if "default" in schema:
        return schema["default"]
    if schema.get("enum"):
        return schema["enum"][0]
    if "const" in schema:
        return schema["const"]
    kind = schema.get("type")
    if kind == "object" or "properties" in schema:
        return {
            name: _sample(prop, document, depth + 1)
            for name, prop in schema.get("properties", {}).items()
        }
    if kind == "array":
        return [_sample(schema.get("items", {}), document, depth + 1)]
    if kind == "string":
        return schema.get("format", "") if schema.get("format") in {"date", "date-time", "uuid", "email"} else "string"
    if kind == "integer":
        return 0
    if kind == "number":
        return 0.0
    if kind == "boolean":
        return True
    if kind == "null":
        return None
    return {}


def _media_example(media: Any, document: dict[str, Any]) -> Any:
    if not isinstance(media, dict):
        return {}
    if "example" in media:
        return media["example"]
    examples = media.get("examples")
    if isinstance(examples, dict) and examples:
        first = _resolve_ref(next(iter(examples.values())), document)
        if isinstance(first, dict) and "value" in first:
            return first["value"]
    return _sample(media.get("schema", {}), document)


def _operation_sample(operation: dict[str, Any], document: dict[str, Any], key: str) -> Any:
    body = operation.get(key, {})
    body = _resolve_ref(body, document)
    if not isinstance(body, dict):
        return {}
    content = body.get("content", {})
    if not isinstance(content, dict) or not content:
        return {}
    media = content.get("application/json") or next(iter(content.values()))
    return _media_example(media, document)


def _response(operation: dict[str, Any], document: dict[str, Any]) -> tuple[int, Any]:
    responses = operation.get("responses", {})
    if not isinstance(responses, dict) or not responses:
        return 200, {}
    status = next((code for code in ("200", "201", "202", "default") if code in responses), next(iter(responses)))
    response = _resolve_ref(responses[status], document)
    status_code = int(status) if str(status).isdigit() else 200
    if not isinstance(response, dict):
        return status_code, {}
    return status_code, _operation_sample({"response": response}, document, "response")


def _route_pattern(path: str) -> re.Pattern[str]:
    parts = re.split(r"(\{[^/{}]+\})", path)
    pattern = "".join(r"[^/]+" if part.startswith("{") and part.endswith("}") else re.escape(part) for part in parts)
    return re.compile("^" + pattern + "/?$")


def _build_routes(document: dict[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(document, dict):
        raise TypeError("OpenAPI 文档必须是对象")
    if "paths" not in document:
        raise ValueError("OpenAPI 文档缺少有效的 paths 定义")
    paths = document["paths"]
    if not isinstance(paths, dict):
        raise TypeError("OpenAPI 文档的 paths 必须是对象")
    routes = []
    for path, path_item in paths.items():
        if not isinstance(path_item, dict):
            continue
        for method, operation in path_item.items():
            if method.lower() not in HTTP_METHODS or not isinstance(operation, dict):
                continue
            status, response_example = _response(operation, document)
            routes.append(
                {
                    "method": method.upper(),
                    "path": path,
                    "summary": operation.get("summary") or operation.get("description") or "",
                    "request_example": _operation_sample(operation, document, "requestBody"),
                    "request_examples": generate_request_example(document, path, operation),
                    "response_example": response_example,
                    "status": status,
                    "pattern": _route_pattern(path),
                    "operation": operation,
                }
            )
    if not routes:
        raise ValueError("OpenAPI 文档中没有可用的 HTTP 路由")
    return routes


def _load_routes(spec_path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    with spec_path.open("r", encoding="utf-8") as handle:
        document = yaml.safe_load(handle)
    return document, _build_routes(document)


def _json_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8")


def _handler(
    routes: list[dict[str, Any]],
    document: dict[str, Any],
    global_scenario: str | None = None,
) -> type[BaseHTTPRequestHandler]:
    saved_sequences: list[dict[str, Any]] = []

    class MockHandler(BaseHTTPRequestHandler):
        server_version = "Mockdock/0.1.0"

        def log_message(self, format: str, *args: Any) -> None:
            print("[mockdock] " + format % args)

        def _send_json(
            self,
            value: Any,
            status: int = 200,
            headers: dict[str, str] | None = None,
        ) -> None:
            payload = _json_bytes(value)
            self.send_response(status)
            response_headers = {"content-type": ("Content-Type", "application/json; charset=utf-8")}
            for name, header_value in (headers or {}).items():
                lowered = str(name).lower()
                if lowered not in {"content-length", "connection", "transfer-encoding"}:
                    response_headers[lowered] = (str(name), str(header_value))
            response_headers["content-length"] = ("Content-Length", str(len(payload)))
            for name, header_value in response_headers.values():
                self.send_header(name, header_value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(payload)

        def _matching_route(self, method: str, path: str) -> dict[str, Any] | None:
            matches = [
                route
                for route in routes
                if route["method"] == method and route["pattern"].fullmatch(path)
            ]
            if not matches:
                return None
            return max(
                matches,
                key=lambda route: sum(
                    not (part.startswith("{") and part.endswith("}"))
                    for part in route["path"].strip("/").split("/")
                ),
            )

        def _read_json(self) -> Any:
            size = int(self.headers.get("Content-Length", "0") or 0)
            body = self.rfile.read(size) if size else b"{}"
            return json.loads(body)

        def _sequence_base_url(self) -> str:
            address, port = self.server.server_address[:2]
            if address in {"", "0.0.0.0"}:
                address = "127.0.0.1"
            elif address == "::":
                address = "::1"
            if ":" in address and not address.startswith("["):
                address = f"[{address}]"
            return f"http://{address}:{port}"

        def _run_sequence(self, value: Any) -> None:
            try:
                sequence = validate_sequence(value)
            except (TypeError, ValueError) as error:
                self._send_json({"error": str(error)}, 400)
                return

            results: dict[str, dict[str, Any]] = {}
            completed = []
            base_url = self._sequence_base_url()
            for configured_step in sequence["steps"]:
                request_info = None
                try:
                    step = interpolate(configured_step, results)
                    headers = {str(key): str(item) for key, item in step["headers"].items()}
                    if step["scenario"]:
                        headers["X-Mockdock-Scenario"] = step["scenario"]
                    path = step["path"]
                    if path.startswith(("/_mockdock/", "/__mockdock/")):
                        raise ValueError("流程步骤不能调用 Mockdock 管理接口")
                    if step["query"]:
                        query = urlencode(step["query"], doseq=True)
                        path += ("&" if "?" in path else "?") + query
                    body = None
                    if step["body"] is not None:
                        body = json.dumps(step["body"], ensure_ascii=False).encode("utf-8")
                        if not any(name.lower() == "content-type" for name in headers):
                            headers["Content-Type"] = "application/json"
                    request_info = {
                        "method": step["method"],
                        "path": path,
                        "headers": headers,
                        "body": step["body"],
                    }
                    request = Request(
                        base_url + path,
                        data=body,
                        headers=headers,
                        method=step["method"],
                    )
                    try:
                        response = urlopen(request, timeout=10)
                    except HTTPError as error:
                        response = error
                    with response:
                        response_body = response.read()
                        try:
                            decoded_body = json.loads(response_body) if response_body else None
                        except (UnicodeDecodeError, json.JSONDecodeError):
                            decoded_body = response_body.decode("utf-8", errors="replace")
                        response_info = {
                            "status": response.status,
                            "headers": dict(response.headers.items()),
                            "body": decoded_body,
                        }
                    results[step["id"]] = response_info
                    completed.append(
                        {
                            "id": step["id"],
                            "name": step["name"],
                            "step": {"id": step["id"], "name": step["name"]},
                            "request": request_info,
                            "response": response_info,
                            "status": response_info["status"],
                        }
                    )
                except (TypeError, ValueError, URLError, OSError) as error:
                    completed.append(
                        {
                            "id": configured_step["id"],
                            "name": configured_step["name"],
                            "step": {"id": configured_step["id"], "name": configured_step["name"]},
                            "request": request_info,
                            "response": None,
                            "status": None,
                            "error": str(error),
                        }
                    )
                    break
            self._send_json({"name": sequence["name"], "steps": completed})

        def _response(self, route: dict[str, Any], selected: str | None = None) -> dict[str, Any]:
            extension = route["operation"].get("x-mockdock-scenarios")
            scenarios = extension.get("scenarios") if isinstance(extension, dict) else None
            if isinstance(scenarios, dict) and scenarios:
                return resolve_response(
                    route["operation"],
                    selected,
                    global_scenario,
                    default_response={
                        "status": route["status"],
                        "headers": {},
                        "body": route["response_example"],
                    },
                )
            return {
                "status": route["status"],
                "headers": {},
                "body": route["response_example"],
            }

        def _request_body(self) -> Any:
            size = int(self.headers.get("Content-Length", "0") or 0)
            raw = self.rfile.read(size) if size else b""
            if not raw:
                return None
            try:
                return json.loads(raw)
            except (json.JSONDecodeError, UnicodeDecodeError):
                return raw.decode("utf-8", errors="replace")

        def _webhook_api(self, path: str, method: str) -> bool:
            if path == "/_mockdock/webhook/config":
                if method == "GET":
                    self._send_json(playground.config())
                elif method == "POST":
                    payload = self._request_body() or {}
                    if not isinstance(payload, dict):
                        self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                        return True
                    try:
                        self._send_json(playground.configure(payload.get("url", "")))
                    except ValueError as error:
                        self._send_json({"error": str(error)}, 400)
                else:
                    self._send_json({"error": "请求方法不受支持"}, 405)
                return True

            if path == "/_mockdock/webhook/events" and method == "GET":
                self._send_json({"events": playground.events()})
                return True

            parts = path.split("/")
            if len(parts) == 5 and parts[:3] == ["", "_mockdock", "webhook"] and parts[3] == "events":
                if method == "GET":
                    event = playground.event(parts[4])
                    if event is None:
                        self._send_json({"error": "未找到 Webhook 事件"}, 404)
                    else:
                        self._send_json(event)
                    return True

            if len(parts) == 6 and parts[:4] == ["", "_mockdock", "webhook", "events"] and parts[5] == "replay" and method == "POST":
                event = playground.replay(parts[4])
                if event is None:
                    self._send_json({"error": "未找到 Webhook 事件"}, 404)
                else:
                    self._send_json(event)
                return True

            if path.startswith("/_mockdock/webhook/"):
                self._send_json({"error": "未找到 Webhook 管理接口"}, 404)
                return True
            return False

        def _dispatch(self, method: str) -> None:
            parsed = urlsplit(self.path)
            path = parsed.path
            if self._webhook_api(path, method):
                return
            if path == "/_mockdock/sequences" and method == "GET":
                self._send_json({"sequences": saved_sequences})
                return
            if path == "/_mockdock/sequences" and method == "POST":
                try:
                    sequence = validate_sequence(self._read_json())
                except (json.JSONDecodeError, TypeError, ValueError) as error:
                    message = str(error) or "请求内容必须是有效 JSON"
                    self._send_json({"error": message}, 400)
                    return
                for index, saved in enumerate(saved_sequences):
                    if saved["name"] == sequence["name"]:
                        saved_sequences[index] = sequence
                        break
                else:
                    saved_sequences.append(sequence)
                self._send_json({"sequence": sequence})
                return
            if path == "/_mockdock/run-sequence" and method == "POST":
                try:
                    request = self._read_json()
                except json.JSONDecodeError:
                    self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                    return
                self._run_sequence(request)
                return
            if path == "/_mockdock/routes" and method == "GET":
                visible = [
                    {
                        key: route[key]
                        for key in (
                            "method",
                            "path",
                            "summary",
                            "request_example",
                            "request_examples",
                            "response_example",
                        )
                    }
                    for route in routes
                ]
                self._send_json({"routes": visible})
                return
            if path == "/__mockdock/openapi" and method in {"GET", "HEAD"}:
                web_document = {**document, "x-mockdock-global-scenario": global_scenario}
                self._send_json(web_document)
                return
            if path == "/__mockdock/health" and method in {"GET", "HEAD"}:
                self._send_json({"status": "ok"})
                return
            if path == "/" and method in {"GET", "HEAD"}:
                from .web import index_html

                payload = index_html().encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                if method != "HEAD":
                    self.wfile.write(payload)
                return

            if path == "/_mockdock/try" and method == "POST":
                size = int(self.headers.get("Content-Length", "0") or 0)
                body = self.rfile.read(size) if size else b""
                try:
                    request = json.loads(body or b"{}")
                except json.JSONDecodeError:
                    self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                    return
                if not isinstance(request, dict):
                    self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                    return
                route = self._matching_route(
                    str(request.get("method", "GET")).upper(),
                    str(request.get("path", "/")),
                )
                if route:
                    response = self._response(route, request.get("scenario"))
                    self._send_json(
                        {"status": response["status"], "body": response["body"]}
                    )
                else:
                    self._send_json({"error": "未找到模拟路由"}, 404)
                return

            route = self._matching_route(method, path)
            if route:
                query = parse_qs(parsed.query)
                selected = self.headers.get("X-Mockdock-Scenario") or next(
                    iter(query.get("__scenario", [])), None
                )
                response = self._response(route, selected)
                request_body = self._request_body()
                playground.dispatch(
                    {
                        "method": method,
                        "path": self.path,
                        "headers": dict(self.headers.items()),
                        "body": request_body,
                    },
                    response,
                )
                self._send_json(response["body"], response["status"], response["headers"])
            else:
                matching_path = [
                    item for item in routes if item["pattern"].fullmatch(path)
                ]
                if matching_path:
                    allowed = sorted({item["method"] for item in matching_path})
                    self._send_json({"error": "请求方法不受支持", "allowed": allowed}, 405)
                else:
                    self._send_json({"error": "未找到模拟路由", "path": path}, 404)

        def do_GET(self) -> None:
            self._dispatch("GET")

        def do_POST(self) -> None:
            self._dispatch("POST")

        def do_PUT(self) -> None:
            self._dispatch("PUT")

        def do_PATCH(self) -> None:
            self._dispatch("PATCH")

        def do_DELETE(self) -> None:
            self._dispatch("DELETE")

        def do_OPTIONS(self) -> None:
            self._dispatch("OPTIONS")

        def do_HEAD(self) -> None:
            self._dispatch("HEAD")

        def do_TRACE(self) -> None:
            self._dispatch("TRACE")

    return MockHandler


def create_server(
    spec_path: str | Path,
    host: str = "127.0.0.1",
    port: int = 0,
    global_scenario: str | None = None,
) -> ThreadingHTTPServer:
    """Create a server instance for embedding or end-to-end checks."""
    document, routes = _load_routes(Path(spec_path).expanduser())
    return ThreadingHTTPServer(
        (host, port), _handler(routes, document, global_scenario)
    )


def make_server(
    document: dict[str, Any],
    host: str = "127.0.0.1",
    port: int = 8000,
    global_scenario: str | None = None,
) -> ThreadingHTTPServer:
    """Create a server from a loaded OpenAPI document."""
    routes = _build_routes(document)
    return ThreadingHTTPServer(
        (host, port), _handler(routes, document, global_scenario)
    )


def main(argv: list[str] | None = None) -> int:
    from mockdock.cli import main as cli_main

    return cli_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
