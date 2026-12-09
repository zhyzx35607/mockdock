"""mockdock 命令行入口。"""

from __future__ import annotations

import argparse
from pathlib import Path

from mockdock.openapi import OpenAPILoadError, load_openapi


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mockdock",
        description="从 OpenAPI 文档启动本地模拟服务，并在网页中试请求。",
    )
    parser.add_argument("-s", "--文档", "--spec", dest="spec", required=True, help="OpenAPI JSON/YAML 文件路径")
    parser.add_argument("--主机", "--host", dest="host", default="127.0.0.1", help="监听地址，默认 127.0.0.1")
    parser.add_argument("-p", "--端口", "--port", dest="port", type=int, default=8000, help="监听端口，默认 8000")
    parser.add_argument("--场景", "--scenario", dest="scenario", help="全局默认响应场景名称，可被请求级选择覆盖")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error("端口必须在 0 到 65535 之间")

    try:
        document = load_openapi(args.spec)
    except OpenAPILoadError as exc:
        parser.error(str(exc))

    try:
        from mockdock.server import make_server
    except ImportError as exc:
        parser.error(f"模拟服务尚未就绪：{exc}")

    spec_path = Path(args.spec).expanduser()
    server = make_server(
        host=args.host,
        port=args.port,
        document=document,
        global_scenario=args.scenario,
        spec_path=spec_path,
        har_store_path=spec_path.with_suffix(spec_path.suffix + ".mockdock-har.json"),
    )
    address, port = server.server_address[:2]
    print(f"Mockdock 已启动：http://{address}:{port}/")
    if args.scenario:
        print(f"全局默认场景：{args.scenario}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nMockdock 已停止。")
    finally:
        server.server_close()
    return 0
