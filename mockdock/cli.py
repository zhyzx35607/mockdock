"""mockdock 命令行入口。"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request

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
        description="导入 OpenAPI JSON/YAML 文档并启动本地模拟服务，或运行本地验收用例。打开服务管理页可导入浏览器 HAR、编辑路由、试请求或导出 Postman 集合和 OpenAPI 文档。",
        epilog=(
            "启动导入接口：\n"
            "  mockdock --导入-openapi examples/openapi.yaml\n"
            "  python -m mockdock --文档 examples/openapi.yaml --端口 8000\n"
            "运行验收用例（先启动待测服务）：\n"
            "  mockdock --运行验收用例 examples/acceptance.json --目标地址 http://127.0.0.1:8000\n"
            "管理已运行服务中的全局响应场景：\n"
            "  mockdock --管理地址 http://127.0.0.1:8000 --查看场景\n"
            "  mockdock --管理地址 http://127.0.0.1:8000 --设置全局场景 empty\n"
            "  mockdock --管理地址 http://127.0.0.1:8000 --清除全局场景\n"
            "管理已运行服务中的 WorkBuddy：\n"
            "  mockdock --管理地址 http://127.0.0.1:8000 --查看-workbuddy\n"
            "  mockdock --管理地址 http://127.0.0.1:8000 --选择模型 workbuddy-local --选择-workbuddy-场景 success\n"
            "  mockdock --管理地址 http://127.0.0.1:8000 --导出-workbuddy-replays replays.json\n"
            "管理已运行服务中的顺序响应播放：\n"
            "  mockdock --管理地址 http://127.0.0.1:8000 --查看-顺序播放\n"
            "  mockdock --管理地址 http://127.0.0.1:8000 --配置-顺序播放 "
            "'GET /orders/{order_id}' '{\"steps\":[...],\"mode\":\"hold\"}'\n"
            "  mockdock --管理地址 http://127.0.0.1:8000 --复位-顺序播放 'GET /orders/{order_id}'\n"
            "  mockdock --管理地址 http://127.0.0.1:8000 --清除-顺序播放 'GET /orders/{order_id}'\n"
            "从浏览器 HAR 导入：启动服务后打开管理页，选择“导入 HAR”，上传 HAR 并勾选接口。\n"
            "导出 Postman 集合：\n"
            "  mockdock --文档 openapi.yaml --导出-postman mock.postman_collection.json "
            "--集合名称 本地接口 --环境地址 http://127.0.0.1:8000\n"
            "默认保留响应示例；传入 --不含响应示例 可省略。\n"
            "导出 OpenAPI 文档：\n"
            "  mockdock --文档 openapi.yaml --导出-openapi exported-openapi.json "
            "--标题 \"Mockdock API\" --版本 1.0.0"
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
    parser.add_argument(
        "--管理地址",
        "--management-url",
        dest="management_url",
        metavar="URL",
        help="已运行 Mockdock 服务的地址，用于全局场景、WorkBuddy 和顺序响应管理操作",
    )
    parser.add_argument(
        "--查看场景",
        "--show-global-scenario",
        dest="global_scenario_list",
        action="store_true",
        help="查看服务端当前全局默认响应场景及可选场景",
    )
    parser.add_argument(
        "--设置全局场景",
        "--set-global-scenario",
        dest="global_scenario",
        metavar="名称",
        help="更新已运行服务的全局默认响应场景；启动时使用 --场景",
    )
    parser.add_argument(
        "--清除全局场景",
        "--clear-global-scenario",
        dest="global_scenario_clear",
        action="store_true",
        help="清除已运行服务的全局默认响应场景，恢复各接口默认场景",
    )
    parser.add_argument(
        "--查看-workbuddy",
        "--list-workbuddy",
        dest="workbuddy_list",
        action="store_true",
        help="列出服务端 WorkBuddy 模型和场景目录",
    )
    parser.add_argument(
        "--选择模型",
        "--workbuddy-model",
        dest="workbuddy_model",
        metavar="名称",
        help="更新服务端当前选中的 WorkBuddy 模型",
    )
    parser.add_argument(
        "--选择-workbuddy-场景",
        "--选择场景",
        "--workbuddy-scenario",
        dest="workbuddy_scenario",
        metavar="名称",
        help="更新服务端当前选中的 WorkBuddy 场景",
    )
    parser.add_argument(
        "--导出-workbuddy-replays",
        "--export-workbuddy-replays",
        dest="workbuddy_replays_output",
        metavar="文件",
        help="导出服务端脱敏重放 JSON；使用 - 输出到终端",
    )
    parser.add_argument(
        "--查看-顺序播放",
        "--查看顺序播放",
        "--查看顺序",
        "--list-ordered-response-playback",
        "--list-ordered-playback",
        "--list-sequential-responses",
        dest="ordered_playback_list",
        action="store_true",
        help="列出服务端路由的顺序响应播放配置和进度",
    )
    parser.add_argument(
        "--配置-顺序播放",
        "--configure-ordered-response-playback",
        dest="ordered_playback_config_args",
        nargs="+",
        metavar="参数",
        help="配置顺序响应播放；可传入配置文件，或依次传入路由和 JSON 配置",
    )
    parser.add_argument(
        "--复位-顺序播放",
        "--reset-ordered-response-playback",
        dest="ordered_playback_reset",
        nargs="?",
        const="",
        metavar="路由",
        help="复位指定路由的顺序响应播放进度",
    )
    parser.add_argument(
        "--清除-顺序播放",
        "--clear-ordered-response-playback",
        dest="ordered_playback_clear",
        nargs="?",
        const="",
        metavar="路由",
        help="清除指定路由的顺序响应播放配置",
    )
    parser.add_argument(
        "--顺序播放路由",
        "--ordered-response-playback-route",
        dest="ordered_playback_route",
        metavar="路由",
        help="顺序响应播放操作使用的路由 ID，例如 GET /orders/{order_id}",
    )
    parser.add_argument(
        "--顺序播放配置",
        "--ordered-response-playback-config",
        dest="ordered_playback_config",
        metavar="JSON或文件",
        help="顺序响应播放的完整 JSON 配置或配置文件",
    )
    parser.add_argument(
        "--顺序播放步骤",
        "--ordered-response-playback-steps",
        dest="ordered_playback_steps",
        metavar="JSON或文件",
        help="顺序响应播放步骤数组的 JSON 或文件",
    )
    parser.add_argument(
        "--顺序播放结束模式",
        "--ordered-response-playback-mode",
        dest="ordered_playback_mode",
        choices=("hold", "loop"),
        metavar="模式",
        help="顺序播放结束方式：hold（保持末步）或 loop（循环）",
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

    has_global_scenario_action = any(
        (
            args.global_scenario_list,
            args.global_scenario is not None,
            args.global_scenario_clear,
        )
    )
    has_workbuddy_action = any(
        (
            args.workbuddy_list,
            args.workbuddy_model is not None,
            args.workbuddy_scenario is not None,
            args.workbuddy_replays_output is not None,
        )
    )
    has_ordered_configuration = any(
        (
            args.ordered_playback_config_args is not None,
            args.ordered_playback_config is not None,
            args.ordered_playback_steps is not None,
            args.ordered_playback_mode is not None,
        )
    )
    has_ordered_action = any(
        (
            args.ordered_playback_list,
            has_ordered_configuration,
            args.ordered_playback_reset is not None,
            args.ordered_playback_clear is not None,
            args.ordered_playback_route is not None,
        )
    )
    if args.management_url and not any(
        (has_global_scenario_action, has_workbuddy_action, has_ordered_action)
    ):
        parser.error("--管理地址 需要搭配一个全局场景、WorkBuddy 或顺序播放管理操作")
    if has_global_scenario_action and (has_workbuddy_action or has_ordered_action):
        parser.error("全局场景管理操作不能与 WorkBuddy 或顺序播放管理操作同时使用")
    if has_workbuddy_action and has_ordered_action:
        parser.error("WorkBuddy 管理操作不能与顺序播放管理操作同时使用")
    if has_global_scenario_action:
        if not args.management_url:
            parser.error("全局场景管理操作需要同时指定 --管理地址")
        if args.spec is not None or args.acceptance_cases is not None:
            parser.error("全局场景管理操作不能与 --文档 或 --运行验收用例 同时使用")
        if args.target_url:
            parser.error("全局场景管理操作不能与 --目标地址 同时使用")
        if args.postman_output or args.openapi_output:
            parser.error("全局场景管理操作不能与文档导出选项同时使用")
        global_scenario_operations = sum(
            (
                args.global_scenario_list,
                args.global_scenario is not None,
                args.global_scenario_clear,
            )
        )
        if global_scenario_operations > 1:
            parser.error("--查看场景、--设置全局场景、--清除全局场景 不能同时使用")

        try:
            if args.global_scenario_list:
                result = _workbuddy_request(
                    args.management_url,
                    "GET",
                    "/_mockdock/scenario",
                )
            else:
                result = _workbuddy_request(
                    args.management_url,
                    "PUT",
                    "/_mockdock/scenario",
                    {"scenario": None if args.global_scenario_clear else args.global_scenario},
                )
            print(_format_json(result))
        except (OSError, ValueError, UnicodeError, urllib.error.URLError) as exc:
            parser.error(f"全局场景管理操作失败：{exc}")
        return 0
    if has_ordered_action:
        if not args.management_url:
            parser.error("顺序播放管理操作需要同时指定 --管理地址")
        if args.spec is not None or args.acceptance_cases is not None:
            parser.error("顺序播放管理操作不能与 --文档 或 --运行验收用例 同时使用")
        if args.target_url:
            parser.error("顺序播放管理操作不能与 --目标地址 同时使用")
        if args.postman_output or args.openapi_output:
            parser.error("顺序播放管理操作不能与文档导出选项同时使用")

        ordered_operations = sum(
            (
                bool(args.ordered_playback_list),
                has_ordered_configuration,
                args.ordered_playback_reset is not None,
                args.ordered_playback_clear is not None,
            )
        )
        if ordered_operations == 0:
            parser.error("顺序播放路由参数需要搭配一个顺序播放管理操作")
        if ordered_operations > 1:
            parser.error("查看、配置、复位、清除顺序播放操作不能同时使用")
        if args.ordered_playback_list and args.ordered_playback_route is not None:
            parser.error("查看顺序播放不能与路由参数同时使用")
        if has_ordered_configuration and (
            args.ordered_playback_reset is not None or args.ordered_playback_clear is not None
        ):
            parser.error("配置顺序播放不能与复位或清除同时使用")

        try:
            if args.ordered_playback_list:
                result = _workbuddy_request(
                    args.management_url,
                    "GET",
                    "/_mockdock/ordered-response-playback",
                )
                print(_format_json(result))
            elif has_ordered_configuration:
                payload = _build_ordered_playback_payload(args)
                result = _workbuddy_request(
                    args.management_url,
                    "PUT",
                    "/_mockdock/ordered-response-playback",
                    payload,
                )
                print(_format_json(result))
            elif args.ordered_playback_reset is not None:
                route_id = _resolve_ordered_playback_route(
                    args.ordered_playback_reset,
                    args.ordered_playback_route,
                )
                result = _workbuddy_request(
                    args.management_url,
                    "POST",
                    "/_mockdock/ordered-response-playback/reset",
                    {"route_id": route_id},
                )
                print(_format_json(result))
            else:
                route_id = _resolve_ordered_playback_route(
                    args.ordered_playback_clear,
                    args.ordered_playback_route,
                )
                result = _workbuddy_request(
                    args.management_url,
                    "DELETE",
                    "/_mockdock/ordered-response-playback",
                    {"route_id": route_id},
                )
                print(_format_json(result))
        except (OSError, ValueError, UnicodeError, urllib.error.URLError) as exc:
            parser.error(f"顺序播放管理操作失败：{exc}")
        return 0
    if has_workbuddy_action:
        if not args.management_url:
            parser.error("WorkBuddy 管理操作需要同时指定 --管理地址")
        if args.spec is not None or args.acceptance_cases is not None:
            parser.error("WorkBuddy 管理操作不能与 --文档 或 --运行验收用例 同时使用")
        if args.target_url:
            parser.error("WorkBuddy 管理操作不能与 --目标地址 同时使用")
        if args.postman_output or args.openapi_output:
            parser.error("WorkBuddy 管理操作不能与文档导出选项同时使用")
        if args.workbuddy_list and (
            args.workbuddy_model is not None
            or args.workbuddy_scenario is not None
            or args.workbuddy_replays_output is not None
        ):
            parser.error("--查看-workbuddy 不能与其他 WorkBuddy 操作同时使用")
        if args.workbuddy_replays_output is not None and (
            args.workbuddy_model is not None or args.workbuddy_scenario is not None
        ):
            parser.error("--导出-workbuddy-replays 不能与模型或场景选择同时使用")

        try:
            if args.workbuddy_list:
                result = _workbuddy_request(args.management_url, "GET", "/_mockdock/workbuddy")
                print(_format_json(result))
            elif args.workbuddy_replays_output is not None:
                result = _workbuddy_request(
                    args.management_url,
                    "GET",
                    "/_mockdock/workbuddy/replays/export",
                )
                content = _format_json(result)
                if args.workbuddy_replays_output == "-":
                    print(content)
                else:
                    output_path = Path(args.workbuddy_replays_output).expanduser()
                    output_path.write_text(content + "\n", encoding="utf-8")
                    print(f"已导出 WorkBuddy 脱敏重放记录：{output_path}")
            else:
                payload = {}
                if args.workbuddy_model is not None:
                    payload["model"] = args.workbuddy_model
                if args.workbuddy_scenario is not None:
                    payload["scenario"] = args.workbuddy_scenario
                result = _workbuddy_request(
                    args.management_url,
                    "PUT",
                    "/_mockdock/workbuddy",
                    payload,
                )
                if result is None:
                    print("已更新 WorkBuddy 模型/场景选择。")
                else:
                    print(_format_json(result))
        except (OSError, ValueError, UnicodeError, urllib.error.URLError) as exc:
            parser.error(f"WorkBuddy 管理操作失败：{exc}")
        return 0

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
            from mockdock.openapi_export import export_openapi_with_warnings

            routes = _build_routes(document)
            exported_document, warnings = export_openapi_with_warnings(
                document,
                routes,
                title=args.openapi_title,
                version=args.openapi_version,
            )
            content = json.dumps(exported_document, ensure_ascii=False, indent=2)
            for warning in warnings:
                print(f"导出提示：{warning}", file=sys.stderr)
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
    browser_host = "127.0.0.1" if address in {"0.0.0.0", "::"} else address
    if ":" in browser_host and not browser_host.startswith("["):
        browser_host = f"[{browser_host}]"
    base_url = f"http://{browser_host}:{port}"
    print(f"请求示例：{_startup_request_example(document, base_url)}")
    print(f"管理页面：{base_url}/")
    if args.scenario:
        print(f"全局默认场景：{args.scenario}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nMockdock 已停止。")
    finally:
        server.server_close()
    return 0


def _startup_request_example(document: dict[str, object], base_url: str) -> str:
    paths = document.get("paths", {})
    methods = ("get", "post", "put", "patch", "delete", "options", "head", "trace")
    route = None
    if isinstance(paths, dict):
        for method in methods:
            route = next(
                (
                    (method, path)
                    for path, path_item in paths.items()
                    if isinstance(path, str)
                    and isinstance(path_item, dict)
                    and isinstance(path_item.get(method), dict)
                ),
                None,
            )
            if route is not None:
                break
    if route is None:
        return f"curl -i {shlex.quote(base_url + '/_mockdock/routes')}"

    method, path = route
    example_path = re.sub(r"\{[^{}]+\}", "1", path)
    request_url = base_url + urllib.parse.quote(example_path, safe="/%:@!$&'()*+,;=-._~")
    command = "curl -i"
    if method != "get":
        command += f" -X {method.upper()}"
    return f"{command} {shlex.quote(request_url)}"


def _read_json_input(value: str, label: str) -> object:
    text = value.strip()
    if not text:
        raise ValueError(f"{label} 不能为空")
    if text.startswith("{") or text.startswith("["):
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{label} 不是有效 JSON：{exc}") from exc

    path = Path(value).expanduser()
    try:
        content = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"无法读取{label}文件 {path}：{exc}") from exc
    try:
        return json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{label}文件不是有效 JSON：{exc}") from exc


def _build_ordered_playback_payload(args: argparse.Namespace) -> dict[str, object]:
    payload: dict[str, object] = {}
    config_args = args.ordered_playback_config_args
    route_id = args.ordered_playback_route

    if config_args is not None:
        if len(config_args) > 2:
            raise ValueError("--配置-顺序播放 最多接收路由和一个 JSON 配置")
        if len(config_args) == 2:
            route_id = route_id or config_args[0]
            config_value = config_args[1]
        else:
            config_value = config_args[0]
        parsed = _read_json_input(config_value, "顺序播放配置")
        if not isinstance(parsed, dict):
            raise ValueError("顺序播放配置必须是 JSON 对象")
        payload.update(parsed)

    if args.ordered_playback_config is not None:
        parsed = _read_json_input(args.ordered_playback_config, "顺序播放配置")
        if not isinstance(parsed, dict):
            raise ValueError("顺序播放配置必须是 JSON 对象")
        payload.update(parsed)

    if args.ordered_playback_steps is not None:
        steps = _read_json_input(args.ordered_playback_steps, "顺序播放步骤")
        if not isinstance(steps, list):
            raise ValueError("顺序播放步骤必须是 JSON 数组")
        payload["steps"] = steps
    if args.ordered_playback_mode is not None:
        payload["mode"] = args.ordered_playback_mode

    configured_route = payload.get("route_id")
    if route_id is not None:
        if not isinstance(route_id, str) or not route_id.strip():
            raise ValueError("顺序播放路由必须是非空字符串")
        if configured_route is not None and configured_route != route_id:
            raise ValueError("顺序播放路由参数与配置中的 route_id 不一致")
        payload["route_id"] = route_id.strip()
    elif not isinstance(configured_route, str) or not configured_route.strip():
        raise ValueError("配置顺序播放需要指定路由 ID")
    else:
        payload["route_id"] = configured_route.strip()

    return payload


def _resolve_ordered_playback_route(value: str | None, route_id: str | None) -> str:
    selected = value or route_id
    if not isinstance(selected, str) or not selected.strip():
        raise ValueError("顺序播放操作需要指定路由 ID")
    return selected.strip()


def _workbuddy_request(
    management_url: str,
    method: str,
    endpoint: str,
    payload: dict[str, object] | None = None,
) -> object:
    parsed_url = urllib.parse.urlsplit(management_url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise ValueError("--管理地址 必须是有效的 HTTP/HTTPS URL")
    if parsed_url.query or parsed_url.fragment:
        raise ValueError("--管理地址 不能包含查询参数或片段")

    request_data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        request_data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    request = urllib.request.Request(
        management_url.rstrip("/") + endpoint,
        data=request_data,
        headers=headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace").strip()
        if detail:
            try:
                error_body = json.loads(detail)
            except json.JSONDecodeError:
                error_body = detail
            if isinstance(error_body, dict):
                detail = str(error_body.get("error") or error_body.get("message") or error_body.get("detail") or detail)
            if len(detail) > 500:
                detail = detail[:497] + "..."
        reason = f"：{detail}" if detail else ""
        raise ValueError(f"服务返回 HTTP {exc.code} {exc.reason}{reason}") from exc
    except urllib.error.URLError as exc:
        raise ValueError(f"无法连接 {management_url}：{exc.reason}") from exc

    if not body.strip():
        return None
    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        raise ValueError(f"服务返回了无效 JSON：{exc}") from exc


def _format_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def _acceptance_report_has_failures(report: object) -> bool:
    if not isinstance(report, dict):
        return False

    if "passed" in report:
        return not bool(report["passed"])
    return bool(report.get("failed", 0))
