"""Build copyable HTTP request examples from a prepared request."""

from __future__ import annotations

import json
import shlex
from typing import Any


def _string_literal(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def generate_code_examples(request: dict[str, Any]) -> dict[str, str]:
    """Return cURL, Python, and JavaScript examples for a prepared request."""
    method = request.get("method")
    url = request.get("url")
    headers = request.get("headers", {})
    body = request.get("body")
    if not isinstance(method, str) or not method:
        raise ValueError("method 必须是非空字符串")
    if not isinstance(url, str) or not url:
        raise ValueError("url 必须是非空字符串")
    if not isinstance(headers, dict) or any(
        not isinstance(name, str) or not isinstance(value, str)
        for name, value in headers.items()
    ):
        raise ValueError("headers 必须是字符串键和值组成的对象")
    if body is not None and not isinstance(body, str):
        raise ValueError("body 必须是字符串或 null")

    curl_lines = [
        "curl -X " + shlex.quote(method.upper()) + " " + shlex.quote(url)
    ]
    curl_lines.extend(
        "  -H " + shlex.quote(f"{name}: {value}")
        for name, value in headers.items()
    )
    if body is not None:
        curl_lines.append("  --data-raw " + shlex.quote(body))
    curl = " \\\n".join(curl_lines)

    python_lines = [
        "import urllib.error",
        "import urllib.request",
        "",
        f"url = {_string_literal(url)}",
        f"headers = {json.dumps(headers, ensure_ascii=False, indent=4)}",
    ]
    if body is not None:
        python_lines.append(f"body = {_string_literal(body)}.encode('utf-8')")
        python_lines.append(
            f"request = urllib.request.Request(url, data=body, headers=headers, method={_string_literal(method.upper())})"
        )
    else:
        python_lines.append(
            f"request = urllib.request.Request(url, headers=headers, method={_string_literal(method.upper())})"
        )
    python_lines.extend(
        [
            "try:",
            "    with urllib.request.urlopen(request) as response:",
            "        print(response.status)",
            "        print(response.read().decode('utf-8'))",
            "except urllib.error.HTTPError as response:",
            "    print(response.code)",
            "    print(response.read().decode('utf-8'))",
        ]
    )

    javascript_options: dict[str, Any] = {
        "method": method.upper(),
        "headers": headers,
    }
    if body is not None:
        javascript_options["body"] = body
    javascript = "\n".join(
        [
            "(async () => {",
            f"  const response = await fetch({_string_literal(url)}, {json.dumps(javascript_options, ensure_ascii=False, indent=2).replace(chr(10), chr(10) + '  ')});",
            "  console.log(response.status);",
            "  console.log(await response.text());",
            "})().catch(console.error);",
        ]
    )

    return {"curl": curl, "python": "\n".join(python_lines), "javascript": javascript}
