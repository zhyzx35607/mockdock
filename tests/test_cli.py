"""Tests for command-line management actions."""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from mockdock import cli


class GlobalScenarioCliTest(unittest.TestCase):
    management_url = "http://127.0.0.1:8000"

    def test_view_global_scenario(self):
        state = {
            "scenario": "default",
            "scenarios": [{"id": "empty", "name": "空数据", "routes": ["GET /items"]}],
        }
        output = io.StringIO()
        with patch("mockdock.cli._workbuddy_request", return_value=state) as request:
            with redirect_stdout(output):
                result = cli.main(["--管理地址", self.management_url, "--查看场景"])

        self.assertEqual(result, 0)
        self.assertEqual(json.loads(output.getvalue()), state)
        request.assert_called_once_with(
            self.management_url, "GET", "/_mockdock/scenario"
        )

    def test_set_global_scenario(self):
        state = {"scenario": "empty"}
        output = io.StringIO()
        with patch("mockdock.cli._workbuddy_request", return_value=state) as request:
            with redirect_stdout(output):
                result = cli.main(
                    ["--管理地址", self.management_url, "--设置全局场景", "empty"]
                )

        self.assertEqual(result, 0)
        self.assertEqual(json.loads(output.getvalue()), state)
        request.assert_called_once_with(
            self.management_url,
            "PUT",
            "/_mockdock/scenario",
            {"scenario": "empty"},
        )

    def test_clear_global_scenario(self):
        state = {"scenario": None, "scenarios": []}
        output = io.StringIO()
        with patch("mockdock.cli._workbuddy_request", return_value=state) as request:
            with redirect_stdout(output):
                result = cli.main(["--管理地址", self.management_url, "--清除全局场景"])

        self.assertEqual(result, 0)
        self.assertEqual(json.loads(output.getvalue()), state)
        request.assert_called_once_with(
            self.management_url, "PUT", "/_mockdock/scenario", {"scenario": None}
        )

    def test_global_scenario_requires_management_url(self):
        self.assert_cli_error(["--查看场景"], "需要同时指定 --管理地址")
        self.assert_cli_error(["--设置全局场景", "empty"], "需要同时指定 --管理地址")
        self.assert_cli_error(["--清除全局场景"], "需要同时指定 --管理地址")

    def test_global_scenario_actions_are_mutually_exclusive(self):
        for actions in (
            ["--查看场景", "--设置全局场景", "empty"],
            ["--查看场景", "--清除全局场景"],
            ["--设置全局场景", "empty", "--清除全局场景"],
        ):
            with self.subTest(actions=actions):
                self.assert_cli_error(
                    ["--管理地址", self.management_url, *actions], "不能同时使用"
                )

    def test_global_scenario_cannot_mix_with_other_actions(self):
        conflicting_actions = (
            ["--查看-workbuddy"],
            ["--查看-顺序播放"],
            ["--文档", "openapi.yaml"],
            ["--运行验收用例", "acceptance.json"],
            ["--目标地址", self.management_url],
            ["--导出-postman", "postman.json"],
            ["--导出-openapi", "openapi.json"],
        )
        for arguments in conflicting_actions:
            with self.subTest(arguments=arguments):
                self.assert_cli_error(
                    ["--管理地址", self.management_url, "--查看场景", *arguments],
                    "不能与",
                )

    def test_management_failure_has_chinese_error(self):
        with patch("mockdock.cli._workbuddy_request", side_effect=ValueError("未知场景")):
            error_output = io.StringIO()
            with redirect_stderr(error_output), self.assertRaises(SystemExit) as raised:
                cli.main(["--管理地址", self.management_url, "--设置全局场景", "missing"])

        self.assertEqual(raised.exception.code, 2)
        self.assertIn("全局场景管理操作失败：未知场景", error_output.getvalue())

    def test_help_mentions_global_scenario_actions(self):
        help_text = cli.build_parser().format_help()
        self.assertIn("--查看场景", help_text)
        self.assertIn("--设置全局场景", help_text)
        self.assertIn("--清除全局场景", help_text)
        self.assertIn("管理已运行服务中的全局响应场景", help_text)
        self.assertIn("启动时使用 --场景", help_text)

    def test_existing_management_actions_remain_available(self):
        for action, endpoint in (
            ("--查看-workbuddy", "/_mockdock/workbuddy"),
            ("--查看-顺序播放", "/_mockdock/ordered-response-playback"),
        ):
            with self.subTest(action=action):
                with patch("mockdock.cli._workbuddy_request", return_value={}) as request:
                    with redirect_stdout(io.StringIO()):
                        result = cli.main(["--管理地址", self.management_url, action])
                self.assertEqual(result, 0)
                request.assert_called_once_with(self.management_url, "GET", endpoint)

    def assert_cli_error(self, arguments, message):
        error_output = io.StringIO()
        with patch("mockdock.cli._workbuddy_request") as request:
            with redirect_stderr(error_output), self.assertRaises(SystemExit) as raised:
                cli.main(arguments)

        self.assertEqual(raised.exception.code, 2)
        self.assertIn(message, error_output.getvalue())
        request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
