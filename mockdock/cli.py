"""mockdock 命令行入口。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from mockdock.openapi import OpenAPILoadError, load_openapi


class _ChineseHelpFormatter(argparse.RawDescriptionHelpFormatter):
    def _format_usage(self, usage, actions, groups, prefix=None):
        result = super()._format_usage(usage, actions, groups, prefix)
        return result.replace("usage:", "用法:", 1)


class _ChineseArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: 错误: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    parser = _ChineseArgumentParser(
        prog="mockdock",
        description="导入 OpenAPI JSON/YAML 文档并启动本地模拟服务，或运行本地验收用例。打开服务管理页可导入浏览器 HAR、编辑路由、试请求或导出 Postman 集合。",
        epilog=(
            "启动导入接口：\n"
            "  mockdock --导入-openapi examples/openapi.yaml\n"
            "  python -m mockdock --文档 examples/openapi.yaml --端口 8000\n"
            "运行验收用例（先启动待测服务）：\n"
            "  mockdock --运行验收用例 examples/acceptance.json --目标地址 http://127.0.0.1:8000\n"
            "从浏览器 HAR 导入：启动服务后打开管理页，选择“导入 HAR”，上传 HAR 并勾选接口。\n"
            "导出示例：\n"
            "  mockdock --文档 openapi.yaml --导出-postman mock.postman_collection.json "
            "--集合名称 本地接口 --环境地址 http://127.0.0.1:8000\n"
            "默认保留响应示例；传入 --不含响应示例 可省略。"
        ),
        formatter_class=_ChineseHelpFormatter,
        add_help=False,
    )
    parser._action_groups[0].title = "位置参数"
    parser._action_groups[1].title = "选项"
    parser.add_argument("-h", "--help", action="help", help="显示此帮助信息并退出")
    parser.add_argument(
        "-s",
        "--文档",
        "--spec",
        "--导入-openapi",
        dest="spec",
        metavar="文件",
        help="导入 OpenAPI JSON/YAML 文件；默认直接启动其中的 Mock 路由",
    )
    parser.add_argument(
        "--运行验收用例",
        "--run-acceptance-cases",
        dest="acceptance_cases",
        metavar="文件",
        help="运行本地 JSON 验收用例；使用 --目标地址 指定已运行的服务",
    )
    parser.add_argument(
        "--目标地址",
        "--target-url",
        dest="target_url",
        metavar="URL",
        help="验收用例请求的服务地址，例如 http://127.0.0.1:8000",
    )
    parser.add_argument("--主机", "--host", dest="host", default="127.0.0.1", metavar="地址", help="监听地址，默认 127.0.0.1")
    parser.add_argument("-p", "--端口", "--port", dest="port", type=int, default=8000, metavar="端口", help="监听端口，默认 8000")
    parser.add_argument("--场景", "--scenario", dest="scenario", metavar="名称", help="全局默认响应场景名称，可被请求级选择覆盖")
    parser.add_argument(
        "--导出-postman",
        "--export-postman",
        dest="postman_output",
        metavar="文件",
        help="将 OpenAPI 路由导出为 Postman Collection v2.1 后退出；使用 - 输出到终端",
    )
    parser.add_argument(
        "--集合名称",
        "--collection-name",
        dest="collection_name",
        metavar="名称",
        help="Postman 集合名称，默认使用 OpenAPI 文件名",
    )
    parser.add_argument(
        "--环境地址",
        "--base-url",
        dest="base_url",
        metavar="URL",
        help="Postman 请求使用的 Mock 服务地址，默认根据主机和端口生成",
    )
    parser.add_argument(
        "--不含响应示例",
        "--no-response-examples",
        dest="include_responses",
        action="store_false",
        default=True,
        help="导出时省略响应示例",
    )
    parser.add_argument(
        "--导出-openapi",
        "--export-openapi",
        dest="openapi_output",
        metavar="文件",
        help="根据 OpenAPI 文档中的 Mock 路由生成新的 OpenAPI JSON 文档并退出；使用 - 输出到终端",
    )
    parser.add_argument(
        "--标题",
        "--title",
        "--openapi-title",
        dest="openapi_title",
        metavar="名称",
        help="导出 OpenAPI 文档的标题，默认沿用输入文档标题",
    )
    parser.add_argument(
        "--版本",
        "--version",
        "--openapi-version",
        dest="openapi_version",
        metavar="版本",
        help="导出 OpenAPI 文档的版本，默认沿用输入文档版本",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.acceptance_cases is not None:
        if args.spec is not None:
            parser.error("--运行验收用例 不能与 --文档 同时使用")
        if not args.target_url:
            parser.error("--运行验收用例 需要同时指定 --目标地址")

        try:
            from mockdock.acceptance_cases import load_cases, run_cases

            cases = load_cases(args.acceptance_cases)
            report = run_cases(args.target_url, cases)
        except (ImportError, OSError, ValueError) as exc:
            parser.error(f"验收用例运行失败：{exc}")

        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1 if _acceptance_report_has_failures(report) else 0

    if args.spec is None:
        parser.error("必须指定 --文档 或 --运行验收用例")
    if args.target_url:
        parser.error("--目标地址 仅用于 --运行验收用例")
    if not 0 <= args.port <= 65535:
        parser.error("端口必须在 0 到 65535 之间")
    if args.postman_output and args.openapi_output:
        parser.error("--导出-postman 与 --导出-openapi 不能同时使用")

    try:
        document = load_openapi(args.spec)
    except OpenAPILoadError as exc:
        parser.error(str(exc))

    if args.postman_output:
        try:
            from mockdock.postman_export import export_collection_json
            from mockdock.server import _build_routes

            collection = export_collection_json(
                _build_routes(document),
                collection_name=args.collection_name or Path(args.spec).stem,
                base_url=args.base_url or f"http://{args.host}:{args.port}",
                include_responses=args.include_responses,
            )
            if args.postman_output == "-":
                print(collection)
            else:
                output_path = Path(args.postman_output).expanduser()
                output_path.write_text(collection + "\n", encoding="utf-8")
                print(f"已导出 Postman 集合：{output_path}")
        except (OSError, ValueError, ImportError) as exc:
            parser.error(f"Postman 集合导出失败：{exc}")
        return 0

    if args.openapi_output:
        try:
            from mockdock.server import _build_routes

            routes = _build_routes(document)
            content = _export_openapi_document(
                document,
                routes,
                title=args.openapi_title,
                version=args.openapi_version,
            )
            if args.openapi_output == "-":
                print(content)
            else:
                output_path = Path(args.openapi_output).expanduser()
                output_path.write_text(content + ("" if content.endswith("\n") else "\n"), encoding="utf-8")
                print(f"已导出 OpenAPI 文档：{output_path}")
        except (ImportError, OSError, TypeError, ValueError) as exc:
            parser.error(f"OpenAPI 文档导出失败：{exc}")
        return 0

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


def _acceptance_report_has_failures(report: object) -> bool:
    if not isinstance(report, dict):
        return False

    if "passed" in report:
        return not bool(report["passed"])
    return bool(report.get("failed", 0))


def _export_openapi_document(
    document: dict[str, object],
    routes: list[dict[str, object]],
    *,
    title: str | None = None,
    version: str | None = None,
) -> str:
    """调用 OpenAPI 导出器，并将结果统一转换为可写入文件的 JSON 文本。

    导出器在不同版本中可能返回 Python 对象，也可能直接返回 JSON 文本。
    CLI 在这里统一处理两种返回值，避免将已经序列化的 JSON 再次编码。
    """
    from mockdock import openapi_export

    info = document.get("info")
    source_info = info if isinstance(info, dict) else {}
    export_title = title or _text_or_none(source_info.get("title")) or "Mockdock API"
    export_version = version or _text_or_none(source_info.get("version")) or "1.0.0"

    exporter = getattr(openapi_export, "export_openapi_document", None)
    if callable(exporter):
        result = exporter(document, routes, title=export_title, version=export_version)
    else:
        exporter_json = getattr(openapi_export, "export_openapi_json", None)
        if not callable(exporter_json):
            raise ImportError("OpenAPI 导出器未提供可用的导出函数")
        result = exporter_json(document, routes, title=export_title, version=export_version)

    if isinstance(result, bytes):
        result = result.decode("utf-8")
    if isinstance(result, str):
        return result
    if isinstance(result, dict):
        return json.dumps(result, ensure_ascii=False, indent=2)
    raise TypeError("OpenAPI 导出器返回了无法识别的结果")


def _text_or_none(value: object) -> str | None:
    return value if isinstance(value, str) and value else None
