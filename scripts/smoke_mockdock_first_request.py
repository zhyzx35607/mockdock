#!/usr/bin/env python3
"""通过隔离安装、正式 CLI 和 Chromium 验证首次请求体验。"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
STARTUP_TIMEOUT_SECONDS = 30
REQUEST_TIMEOUT_SECONDS = 10
EXPECTED_BOOKS = [
    {
        "id": "book-001",
        "title": "百年孤独",
        "author": "加西亚·马尔克斯",
    },
    {
        "id": "book-002",
        "title": "小王子",
        "author": "安托万·德·圣埃克苏佩里",
    },
]
EXPECTED_CREATED_BOOK = {
    "id": "book-003",
    "title": "新书",
    "author": "李四",
}


def _select_temp_root() -> Path:
    candidate = Path(os.environ.get("TMPDIR") or tempfile.gettempdir())
    try:
        candidate.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise RuntimeError(f"临时目录不可用：{candidate}") from error
    if not os.access(candidate, os.W_OK | os.X_OK):
        raise RuntimeError(f"临时目录不可写：{candidate}")
    return candidate


def _find_browser_executable() -> str:
    candidates = [
        os.environ.get("MOCKDOCK_BROWSER_EXECUTABLE"),
        "google-chrome",
        "google-chrome-stable",
        "chromium",
        "chromium-browser",
    ]
    for candidate in candidates:
        if not candidate:
            continue
        executable = candidate if Path(candidate).is_file() else shutil.which(candidate)
        if executable and Path(executable).is_file():
            return executable

    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError:
        pass
    else:
        try:
            with sync_playwright() as playwright:
                executable = Path(playwright.chromium.executable_path)
        except (OSError, PlaywrightError):
            executable = None
        if executable and executable.is_file() and os.access(executable, os.X_OK):
            return str(executable)

    raise RuntimeError(
        "未找到可访问的 Chrome/Chromium；请安装 Playwright Chromium，"
        "或设置 MOCKDOCK_BROWSER_EXECUTABLE 指向可执行的系统浏览器。"
    )


def _stage_project(project_path: Path) -> None:
    project_path.mkdir()
    shutil.copy2(ROOT / "pyproject.toml", project_path / "pyproject.toml")
    shutil.copy2(ROOT / "README.md", project_path / "README.md")
    shutil.copytree(ROOT / "mockdock", project_path / "mockdock")
    (project_path / "examples").mkdir()
    shutil.copy2(
        ROOT / "examples" / "openapi.yaml",
        project_path / "examples" / "openapi.yaml",
    )


def _run_logged(
    command: list[str],
    cwd: Path,
    environment: dict[str, str],
    execution: list[str],
) -> None:
    execution.append(f"$ {' '.join(command)}")
    result = subprocess.run(
        command,
        cwd=cwd,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.stdout:
        execution.append(result.stdout.rstrip())
    if result.stderr:
        execution.append(result.stderr.rstrip())
    execution.append(f"退出状态：{result.returncode}")
    if result.returncode != 0:
        raise RuntimeError(
            f"命令执行失败（{result.returncode}）：{' '.join(command)}"
        )


def _wait_for_server(process: subprocess.Popen[bytes], log_path: Path) -> str:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    startup_pattern = re.compile(rb"Mockdock \xe5\xb7\xb2\xe5\x90\xaf\xe5\x8a\xa8\xef\xbc\x9ahttp://127\.0\.0\.1:(\d+)/")
    while time.monotonic() < deadline:
        if process.poll() is not None:
            details = log_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(
                f"正式 CLI 在启动前退出（{process.returncode}）：\n{details}"
            )
        match = startup_pattern.search(log_path.read_bytes())
        if match:
            return f"http://127.0.0.1:{int(match.group(1))}"
        time.sleep(0.05)
    details = log_path.read_text(encoding="utf-8", errors="replace")
    raise RuntimeError(
        f"正式 CLI 在 {STARTUP_TIMEOUT_SECONDS} 秒内未启动：\n{details}"
    )


def _stop_server(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def _display_path(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _post_example_request(base_url: str) -> tuple[int, object]:
    request = Request(
        f"{base_url}/api/books",
        data=json.dumps(
            {"title": "新书", "author": "李四"}, ensure_ascii=False
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        return response.status, json.loads(response.read())


def _check_browser_first_request(
    base_url: str, screenshot_path: Path, browser_executable: str
) -> dict[str, object]:
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError("隔离环境未能导入 Playwright。") from error

    screenshot_path.parent.mkdir(parents=True, exist_ok=True)
    page = None
    console_errors: list[str] = []
    page_errors: list[str] = []
    server_errors: list[str] = []
    failed_requests: list[str] = []
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=True,
                executable_path=browser_executable,
                args=["--no-sandbox"],
            )
            page = browser.new_page(viewport={"width": 1440, "height": 1500})
            page.on(
                "console",
                lambda message: console_errors.append(message.text)
                if message.type == "error"
                else None,
            )
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            page.on(
                "response",
                lambda response: server_errors.append(
                    f"{response.status} {response.url}"
                )
                if response.status >= 500
                else None,
            )
            page.on(
                "requestfailed",
                lambda request: failed_requests.append(
                    f"{request.method} {request.url}: {request.failure}"
                ),
            )

            page.goto(base_url, wait_until="domcontentloaded")
            page.locator(".first-request-guide").wait_for(
                state="visible", timeout=REQUEST_TIMEOUT_SECONDS * 1000
            )
            endpoint = page.locator(".first-request-endpoint").inner_text()
            if endpoint != "GET /api/books":
                raise AssertionError(f"页面初始示例接口不正确：{endpoint!r}")
            page.get_by_role("button", name="发送示例请求").click()

            page.wait_for_function(
                "document.querySelector('#response-status')?.textContent.startsWith('200')",
                timeout=REQUEST_TIMEOUT_SECONDS * 1000,
            )
            response_panel = page.locator(".response").filter(
                has=page.locator("#response-status")
            )
            response_body = json.loads(
                response_panel.locator(":scope > pre").inner_text()
            )
            if response_body != EXPECTED_BOOKS:
                raise AssertionError(f"页面响应正文不正确：{response_body!r}")

            page.wait_for_function(
                """
                () => Array.from(document.querySelectorAll(
                    '#route-request-history-list .route-request-record'
                )).some(record => {
                    const summary = record.querySelector('summary');
                    return summary?.querySelector('.method')?.textContent?.trim() === 'GET'
                        && summary?.querySelector('.request-record-path')?.textContent?.trim() === '/api/books'
                        && summary?.querySelector('.request-record-response-status')?.textContent?.trim() === 'HTTP 200';
                })
                """,
                timeout=REQUEST_TIMEOUT_SECONDS * 1000,
            )
            history_rows = page.locator(
                "#route-request-history-list .route-request-record"
            )
            history_row = (
                history_rows
                .filter(
                    has=page.locator(
                        "summary .method", has_text=re.compile(r"^GET$")
                    )
                )
                .filter(
                    has=page.locator(
                        "summary .request-record-path",
                        has_text=re.compile(r"^/api/books$"),
                    )
                )
                .filter(
                    has=page.locator(
                        "summary .request-record-response-status",
                        has_text=re.compile(r"^HTTP 200$"),
                    )
                )
                .first
            )
            history_row.wait_for(
                state="visible", timeout=REQUEST_TIMEOUT_SECONDS * 1000
            )
            history_method = history_row.locator("summary .method").inner_text()
            history_path = history_row.locator(
                "summary .request-record-path"
            ).inner_text()
            history_status = history_row.locator(
                "summary .request-record-response-status"
            ).inner_text()
            if (history_method, history_path, history_status) != (
                "GET",
                "/api/books",
                "HTTP 200",
            ):
                raise AssertionError(
                    "请求记录的方法、路径或状态不正确："
                    f"{history_method!r} {history_path!r} {history_status!r}"
                )
            history_row.locator("summary").click()
            history_response = json.loads(
                history_row.locator(
                    ".request-record-content > .request-log-response-detail"
                ).first.locator("pre").inner_text()
            )
            if history_response.get("body") != EXPECTED_BOOKS:
                raise AssertionError(
                    f"页面请求记录缺少实际响应正文：{history_response!r}"
                )

            request_log_response = page.request.get(
                f"{base_url}/_mockdock/request-log",
                timeout=REQUEST_TIMEOUT_SECONDS * 1000,
            )
            if not request_log_response.ok:
                raise AssertionError(
                    "请求记录 API 返回异常状态："
                    f"{request_log_response.status}"
                )
            logged_requests = request_log_response.json().get("requests", [])
            matching_requests = [
                request
                for request in logged_requests
                if request.get("method") == "GET"
                and request.get("path") == "/api/books"
                and request.get("status") == 200
            ]
            if not matching_requests:
                raise AssertionError(
                    f"请求记录 API 未找到 GET /api/books：{logged_requests!r}"
                )
            logged_response = matching_requests[0].get("response_details", {})
            if logged_response.get("body") != EXPECTED_BOOKS:
                raise AssertionError(
                    f"请求记录 API 未保存实际响应正文：{logged_response!r}"
                )
            if console_errors:
                raise AssertionError(f"浏览器控制台错误：{console_errors!r}")
            if page_errors:
                raise AssertionError(f"浏览器页面错误：{page_errors!r}")
            if server_errors:
                raise AssertionError(f"浏览器收到 HTTP 5xx：{server_errors!r}")

            page.screenshot(path=str(screenshot_path), full_page=True)
            browser.close()
            return {
                "method": history_method,
                "path": history_path,
                "status": history_status,
                "response": response_body,
                "logged_response": logged_response,
            }
    except PlaywrightError as error:
        details = [f"Chromium 首次请求验证失败：{error}"]
        if page is not None:
            details.append(f"当前页面：{page.url}")
            try:
                details.append(f"页面文本：{page.locator('body').inner_text()[:3000]}")
            except PlaywrightError as page_error:
                details.append(f"页面文本读取失败：{page_error}")
        if console_errors:
            details.append(f"浏览器控制台错误：{console_errors!r}")
        if page_errors:
            details.append(f"浏览器页面错误：{page_errors!r}")
        if server_errors:
            details.append(f"浏览器收到 HTTP 5xx：{server_errors!r}")
        if failed_requests:
            details.append(f"浏览器请求失败：{failed_requests!r}")
        raise RuntimeError("\n".join(details)) from error


def main() -> int:
    artifact_dir = Path(
        os.environ.get(
            "MOCKDOCK_ARTIFACT_DIR", str(ROOT / "artifacts" / "first-request")
        )
    )
    screenshot_path = artifact_dir / "first-request.png"
    execution_path = artifact_dir / "execution.log"
    execution: list[str] = ["Mockdock 首次请求端到端实跑记录", ""]
    server_process: subprocess.Popen[bytes] | None = None
    environment = os.environ.copy()
    temporary_root = _select_temp_root()
    tempfile.tempdir = str(temporary_root)
    os.environ["TMPDIR"] = str(temporary_root)
    environment["TMPDIR"] = str(temporary_root)

    try:
        with tempfile.TemporaryDirectory(
            prefix="mockdock-first-request-", dir=str(temporary_root)
        ) as temporary:
            scratch = Path(temporary)
            project_path = scratch / "project"
            venv_path = scratch / "venv"
            _stage_project(project_path)

            environment["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
            environment["PYTHONDONTWRITEBYTECODE"] = "1"

            _run_logged(
                [sys.executable, "-m", "venv", str(venv_path)],
                project_path,
                environment,
                execution,
            )
            venv_python = venv_path / "bin" / "python"
            executable = venv_path / "bin" / "mockdock"
            _run_logged(
                [str(venv_python), "-m", "pip", "install", "-e", "."],
                project_path,
                environment,
                execution,
            )
            browser_executable = _find_browser_executable()
            execution.append(f"系统浏览器：{browser_executable}")

            log_path = scratch / "mockdock.log"
            execution.append(
                "$ mockdock --文档 examples/openapi.yaml --主机 127.0.0.1 --端口 0"
            )
            server_environment = environment | {"PYTHONUNBUFFERED": "1"}
            with log_path.open("wb") as output:
                server_process = subprocess.Popen(
                    [
                        str(executable),
                        "--文档",
                        "examples/openapi.yaml",
                        "--主机",
                        "127.0.0.1",
                        "--端口",
                        "0",
                    ],
                    cwd=project_path,
                    env=server_environment,
                    stdout=output,
                    stderr=subprocess.STDOUT,
                )
                try:
                    base_url = _wait_for_server(server_process, log_path)
                    startup_output = log_path.read_text(encoding="utf-8")
                    execution.extend(startup_output.rstrip().splitlines())
                    if "请求示例：curl -i " not in startup_output:
                        raise AssertionError("CLI 启动输出缺少可复制的请求命令。")
                    if f"{base_url}/api/books" not in startup_output:
                        raise AssertionError("CLI 启动请求命令未指向 GET /api/books。")
                    if f"管理页面：{base_url}/" not in startup_output:
                        raise AssertionError("CLI 启动输出缺少管理页面地址。")

                    execution.append(f"$ POST {base_url}/api/books")
                    post_status, post_body = _post_example_request(base_url)
                    execution.append(f"HTTP {post_status}")
                    execution.append(json.dumps(post_body, ensure_ascii=False))
                    if (post_status, post_body) != (201, EXPECTED_CREATED_BOOK):
                        raise AssertionError(
                            f"POST /api/books 返回不正确：{post_status} {post_body!r}"
                        )

                    browser_result = _check_browser_first_request(
                        base_url, screenshot_path, browser_executable
                    )
                    execution.append("浏览器请求记录：")
                    execution.append(
                        json.dumps(browser_result, ensure_ascii=False, indent=2)
                    )
                    execution.append(f"截图：{_display_path(screenshot_path)}")
                finally:
                    _stop_server(server_process)
                    server_process = None

        execution.append("结果：通过")
        artifact_dir.mkdir(parents=True, exist_ok=True)
        execution_path.write_text("\n".join(execution) + "\n", encoding="utf-8")
        print(
            "首次请求实跑通过：隔离安装、正式 CLI、真实 HTTP 响应、"
            "Chromium 页面与响应记录均已核对。"
        )
        print(f"完整记录：{_display_path(execution_path)}")
        print(f"首次体验截图：{_display_path(screenshot_path)}")
        return 0
    except (
        AssertionError,
        OSError,
        RuntimeError,
        subprocess.CalledProcessError,
        ValueError,
    ) as error:
        execution.append(f"结果：失败：{error}")
        artifact_dir.mkdir(parents=True, exist_ok=True)
        execution_path.write_text("\n".join(execution) + "\n", encoding="utf-8")
        print(f"首次请求实跑失败：{error}", file=sys.stderr)
        print(f"完整记录：{_display_path(execution_path)}", file=sys.stderr)
        return 1
    finally:
        if server_process is not None:
            _stop_server(server_process)


if __name__ == "__main__":
    raise SystemExit(main())
