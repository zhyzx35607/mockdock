"""Run a small HTTP mock server from an OpenAPI document."""

from __future__ import annotations

import argparse
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml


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
    if "enum" in schema and schema["enum"]:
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


def _load_routes(spec_path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    with spec_path.open("r", encoding="utf-8") as handle:
        document = yaml.safe_load(handle)
    if not isinstance(document, dict) or not isinstance(document.get("paths"), dict):
        raise ValueError("OpenAPI 文档缺少有效的 paths 定义")
    routes = []
    for path, path_item in document["paths"].items():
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
                    "response_example": response_example,
                    "status": status,
                    "pattern": _route_pattern(path),
                }
            )
    if not routes:
        raise ValueError("OpenAPI 文档中没有可用的 HTTP 路由")
    return document, routes


def _json_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8")


def _handler(routes: list[dict[str, Any]]) -> type[BaseHTTPRequestHandler]:
    class MockHandler(BaseHTTPRequestHandler):
        server_version = "Mockdock/0.1.0"

        def log_message(self, format: str, *args: Any) -> None:
            print("[mockdock] " + format % args)

        def _send_json(self, value: Any, status: int = 200) -> None:
            payload = _json_bytes(value)
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(payload)

        def _matching_route(self, method: str, path: str) -> dict[str, Any] | None:
            return next(
                (route for route in routes if route["method"] == method and route["pattern"].fullmatch(path)),
                None,
            )

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            if path == "/_mockdock/routes":
                visible = [{key: route[key] for key in ("method", "path", "summary", "request_example", "response_example")} for route in routes]
                self._send_json({"routes": visible})
                return
            if path == "/":
                from .web import render_page

                payload = render_page().encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            route = self._matching_route("GET", path)
            if route:
                self._send_json(route["response_example"], route["status"])
            else:
                self._send_json({"error": "未找到模拟路由", "path": path}, 404)

        def do_POST(self) -> None:
            path = urlsplit(self.path).path
            size = int(self.headers.get("Content-Length", "0") or 0)
            body = self.rfile.read(size) if size else b""
            if path == "/_mockdock/try":
                try:
                    request = json.loads(body or b"{}")
                except json.JSONDecodeError:
                    self._send_json({"error": "请求内容必须是有效 JSON"}, 400)
                    return
                if not isinstance(request, dict):
                    self._send_json({"error": "请求内容必须是 JSON 对象"}, 400)
                    return
                route = self._matching_route(str(request.get("method", "GET")).upper(), str(request.get("path", "/")))
                if route:
                    self._send_json({"status": route["status"], "body": route["response_example"]})
                else:
                    self._send_json({"error": "未找到模拟路由"}, 404)
                return
            route = self._matching_route("POST", path)
            if route:
                self._send_json(route["response_example"], route["status"])
            else:
                self._send_json({"error": "未找到模拟路由", "path": path}, 404)

        def do_PUT(self) -> None:
            self._serve_route("PUT")

        def do_PATCH(self) -> None:
            self._serve_route("PATCH")

        def do_DELETE(self) -> None:
            self._serve_route("DELETE")

        def do_OPTIONS(self) -> None:
            self._serve_route("OPTIONS")

        def do_HEAD(self) -> None:
            self._serve_route("HEAD")

        def do_TRACE(self) -> None:
            self._serve_route("TRACE")

        def _serve_route(self, method: str) -> None:
            path = urlsplit(self.path).path
            route = self._matching_route(method, path)
            if route:
                self._send_json(route["response_example"], route["status"])
            else:
                self._send_json({"error": "未找到模拟路由", "path": path}, 404)

    return MockHandler


def create_server(
    spec_path: str | Path,
    host: str = "127.0.0.1",
    port: int = 0,
) -> ThreadingHTTPServer:
    """Create a server instance for embedding or end-to-end checks."""
    _, routes = _load_routes(Path(spec_path).expanduser())
    return ThreadingHTTPServer((host, port), _handler(routes))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="从 OpenAPI 文档启动本地模拟 API 服务")
    parser.add_argument("-s", "--spec", required=True, help="OpenAPI YAML 或 JSON 文件路径")
    parser.add_argument("-p", "--port", type=int, default=8000, help="服务端口，默认 8000")
    args = parser.parse_args(argv)
    spec_path = Path(args.spec).expanduser()
    try:
        if not spec_path.is_file():
            raise FileNotFoundError(f"找不到 OpenAPI 文件：{spec_path}")
        _, routes = _load_routes(spec_path)
        if not 0 < args.port < 65536:
            raise ValueError("端口必须在 1 到 65535 之间")
    except (OSError, yaml.YAMLError, ValueError) as error:
        print(f"启动失败：{error}", file=sys.stderr)
        return 2

    server = ThreadingHTTPServer(("127.0.0.1", args.port), _handler(routes))
    address, port = server.server_address
    print(f"Mockdock 已启动：http://{address}:{port}")
    print("可用路由：")
    for route in routes:
        summary = f"  {route['summary']}" if route["summary"] else ""
        print(f"  {route['method']:<7} {route['path']}{summary}")
    print("浏览器界面：http://127.0.0.1:" + str(port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nMockdock 服务已停止")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
