"""解析常见的 curl 命令行请求选项。"""

from __future__ import annotations

import json
import shlex
from typing import Any
from urllib.parse import parse_qsl, quote, urlsplit


_DATA_OPTIONS = {
    "-d",
    "--data",
    "--data-ascii",
    "--data-binary",
    "--data-raw",
}
_VALUE_OPTIONS = {
    "-A", "--user-agent", "-b", "--cookie", "-e", "--referer",
    "-m", "--max-time", "--connect-timeout", "-o", "--output",
    "-u", "--user", "-x", "--proxy", "--cacert", "--cert",
    "--key", "--cookie-jar", "--max-redirs", "--retry",
}
_FLAG_OPTIONS = {
    "-s", "--silent", "-S", "--show-error", "-L", "--location",
    "-k", "--insecure", "--compressed", "-i", "--include",
    "--fail", "--fail-with-body", "--globoff", "--path-as-is",
}


def _split_command(command: str) -> list[str]:
    normalized = command.replace("\\\r\n", " ").replace("\\\n", " ")
    try:
        arguments = shlex.split(normalized, comments=True, posix=True)
    except ValueError as exc:
        raise ValueError(f"curl 命令引号不完整：{exc}") from exc

    try:
        curl_index = next(
            index
            for index, argument in enumerate(arguments)
            if argument.rsplit("/", 1)[-1].lower() in {"curl", "curl.exe"}
        )
    except StopIteration as exc:
        raise ValueError("请输入以 curl 开头的命令") from exc
    return arguments[curl_index + 1 :]


def _header_value(header: str) -> tuple[str, str]:
    name, separator, value = header.partition(":")
    if not separator or not name.strip():
        raise ValueError(f"无法解析请求头：{header}")
    return name.strip(), value.strip()


def _urlencode_data_value(value: str) -> str:
    if value.startswith("@"):
        raise _file_content_required(value[1:])
    at_index = value.find("@")
    equals_index = value.find("=")
    if at_index >= 0 and (equals_index < 0 or at_index < equals_index):
        name, file_path = value.split("@", 1)
        raise _file_content_required(file_path)
    if value.startswith("="):
        return quote(value[1:], safe="")
    if "=" in value:
        name, content = value.split("=", 1)
        return f"{name}={quote(content, safe='')}"
    return quote(value, safe="")


def _file_content_required(file_path: str) -> ValueError:
    return ValueError(
        "--data-urlencode 文件引用需要读取本机文件。请改为粘贴文件内容后再导入"
        f"（文件：{file_path}）"
    )


def _split_url(url: str) -> tuple[str, str, dict[str, list[str]]]:
    try:
        parsed = urlsplit(url)
    except ValueError as exc:
        raise ValueError(f"无法解析请求地址：{exc}") from exc
    if parsed.scheme and parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError("curl 请求地址必须使用 HTTP 或 HTTPS")
    if parsed.scheme and not parsed.netloc:
        raise ValueError("curl 请求地址缺少主机名")
    if not parsed.scheme and not url.startswith("/"):
        raise ValueError("curl 请求地址必须是 HTTP(S) 地址或以 / 开头的路径")

    query: dict[str, list[str]] = {}
    for name, value in parse_qsl(parsed.query, keep_blank_values=True):
        query.setdefault(name, []).append(value)
    return parsed.path or "/", parsed.query, query


def parse_curl(command: str) -> dict[str, Any]:
    """解析 curl 命令，返回可供 Mock 路由编辑器使用的请求字段。

    `query` 为保留重复键的多值映射，`body` 为 JSON 值或原始文本，
    `body_text` 保留命令中的原始请求体文本。
    """
    if not isinstance(command, str) or not command.strip():
        raise ValueError("请粘贴 curl 命令")

    arguments = _split_command(command)
    method = ""
    url = ""
    headers: dict[str, str] = {}
    data: list[str] = []
    use_get = False
    use_head = False
    use_json = False
    index = 0

    while index < len(arguments):
        argument = arguments[index]
        index += 1

        if argument in {"-X", "--request"}:
            if index >= len(arguments):
                raise ValueError(f"{argument} 缺少 HTTP 方法")
            method = arguments[index].upper()
            index += 1
        elif argument.startswith("--request="):
            method = argument.split("=", 1)[1].upper()
        elif argument.startswith("-X") and len(argument) > 2:
            method = argument[2:].upper()
        elif argument in {"-H", "--header"}:
            if index >= len(arguments):
                raise ValueError(f"{argument} 缺少请求头")
            name, value = _header_value(arguments[index])
            headers[name] = value
            index += 1
        elif argument.startswith("--header="):
            name, value = _header_value(argument.split("=", 1)[1])
            headers[name] = value
        elif argument.startswith("-H") and len(argument) > 2:
            name, value = _header_value(argument[2:])
            headers[name] = value
        elif argument == "--data-urlencode":
            if index >= len(arguments):
                raise ValueError("--data-urlencode 缺少请求体")
            data.append(_urlencode_data_value(arguments[index]))
            index += 1
        elif argument in _DATA_OPTIONS or argument == "--json":
            if index >= len(arguments):
                raise ValueError(f"{argument} 缺少请求体")
            data.append(arguments[index])
            index += 1
            use_json = use_json or argument == "--json"
        elif argument.startswith("--data-urlencode="):
            data.append(_urlencode_data_value(argument.split("=", 1)[1]))
        elif any(argument.startswith(option + "=") for option in _DATA_OPTIONS | {"--json"}):
            data.append(argument.split("=", 1)[1])
            use_json = use_json or argument.startswith("--json=")
        elif argument.startswith("-d") and len(argument) > 2:
            data.append(argument[2:])
        elif argument in {"-G", "--get"}:
            use_get = True
        elif argument in {"-I", "--head"}:
            use_head = True
        elif argument in {"--url"}:
            if index >= len(arguments):
                raise ValueError("--url 缺少请求地址")
            url = arguments[index]
            index += 1
        elif argument.startswith("--url="):
            url = argument.split("=", 1)[1]
        elif argument in _VALUE_OPTIONS:
            if index >= len(arguments):
                raise ValueError(f"{argument} 缺少参数")
            index += 1
        elif argument in _FLAG_OPTIONS or argument == "--":
            continue
        elif argument.startswith("-"):
            continue
        else:
            url = argument

    if not url:
        raise ValueError("curl 命令中没有请求地址")

    path, raw_query, query = _split_url(url)
    body_text = "&".join(data) if data else ""
    if use_get and data:
        raw_query = f"{raw_query}&{body_text}" if raw_query else body_text
        query = {}
        for name, value in parse_qsl(raw_query, keep_blank_values=True):
            query.setdefault(name, []).append(value)
        body_text = ""

    if use_json and not any(name.lower() == "content-type" for name in headers):
        headers["Content-Type"] = "application/json"
    if method:
        resolved_method = method
    elif use_head:
        resolved_method = "HEAD"
    elif use_get:
        resolved_method = "GET"
    elif data:
        resolved_method = "POST"
    else:
        resolved_method = "GET"

    body: Any = body_text
    if body_text:
        try:
            body = json.loads(body_text)
        except json.JSONDecodeError:
            pass

    return {
        "method": resolved_method,
        "path": path,
        "query": query,
        "headers": headers,
        "body": body,
        "body_text": body_text,
    }


__all__ = ["parse_curl"]
