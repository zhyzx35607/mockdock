"""Regression coverage for the request cURL copy browser launcher."""

import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from scripts import smoke_request_curl_copy as smoke


class RequestCurlCopySmokeTest(unittest.TestCase):
    def test_browser_launch_uses_short_temporary_paths_and_local_node_modules(self):
        root = Path(__file__).resolve().parents[1]
        scratch = Path("/tmp") / ("long-parent-" * 12) / "scratch"
        screenshot = scratch.parent / "evidence.png"
        browser = Path("/browser/chromium")
        output = io.StringIO()
        result = subprocess.CompletedProcess([], 0, "sanitized replay evidence\n", "")
        with (
            patch.dict(os.environ, {"TMPDIR": str(scratch.parent), "NODE_PATH": "stale"}),
            patch.object(smoke.subprocess, "run", return_value=result) as run,
            redirect_stdout(output),
        ):
            smoke._run_browser_smoke(
                "node", root / "tests/browser", browser,
                "http://127.0.0.1:8000", screenshot, scratch,
            )
            self.assertEqual(os.environ["TMPDIR"], str(scratch.parent))
            self.assertEqual(os.environ["NODE_PATH"], "stale")

        run.assert_called_once()
        self.assertEqual(
            run.call_args.args[0],
            ["node", "-e", smoke.NODE_SMOKE, "http://127.0.0.1:8000", str(screenshot)],
        )
        options = run.call_args.kwargs
        self.assertEqual(options["cwd"], scratch)
        self.assertEqual(options["env"]["TMPDIR"], ".")
        self.assertEqual(options["env"]["NODE_PATH"], str(root / "tests/browser/node_modules"))
        self.assertEqual(options["env"]["MOCKDOCK_CHROMIUM_EXECUTABLE"], str(browser))
        self.assertEqual(options["timeout"], smoke.BROWSER_TIMEOUT_SECONDS)
        self.assertEqual(output.getvalue(), "sanitized replay evidence\n")

    def test_browser_failure_preserves_stdout_and_first_exception(self):
        result = subprocess.CompletedProcess([], 1, "replay started\n", "first browser exception\n")
        with patch.object(smoke.subprocess, "run", return_value=result):
            with self.assertRaisesRegex(
                RuntimeError, "Browser cURL copy smoke failed:\nreplay started\nfirst browser exception"
            ):
                smoke._run_browser_smoke(
                    "node", Path("/modules"), Path("/chromium"),
                    "http://127.0.0.1:8000", Path("/evidence.png"), Path("/scratch"),
                )

    def test_browser_timeout_is_not_reported_as_success(self):
        failure = subprocess.TimeoutExpired("node", smoke.BROWSER_TIMEOUT_SECONDS)
        with patch.object(smoke.subprocess, "run", side_effect=failure):
            with self.assertRaises(subprocess.TimeoutExpired):
                smoke._run_browser_smoke(
                    "node", Path("/modules"), Path("/chromium"),
                    "http://127.0.0.1:8000", Path("/evidence.png"), Path("/scratch"),
                )

    def test_browser_dependency_check_prefers_node_browser(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            browser = root / "chromium"
            browser.touch()
            results = [
                subprocess.CompletedProcess([], 0, "", ""),
                subprocess.CompletedProcess([], 0, str(browser), ""),
            ]
            with (
                patch.object(smoke.shutil, "which", return_value="node"),
                patch.object(smoke.subprocess, "run", side_effect=results) as run,
            ):
                self.assertEqual(
                    smoke._check_browser_dependencies(root),
                    ("node", root / "tests/browser", browser),
                )
            self.assertEqual(run.call_count, 2)

    def test_browser_dependency_check_falls_back_to_installed_python_browser(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            browser = root / "python-chromium"
            browser.touch()
            results = [
                subprocess.CompletedProcess([], 0, "", ""),
                subprocess.CompletedProcess([], 0, str(root / "missing-node-chromium"), ""),
                subprocess.CompletedProcess([], 0, str(browser), ""),
            ]
            with (
                patch.object(smoke.shutil, "which", return_value="node"),
                patch.object(smoke.subprocess, "run", side_effect=results),
            ):
                self.assertEqual(
                    smoke._check_browser_dependencies(root),
                    ("node", root / "tests/browser", browser),
                )

    def test_missing_browser_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            results = [
                subprocess.CompletedProcess([], 0, "", ""),
                subprocess.CompletedProcess([], 0, str(root / "missing-node-chromium"), ""),
                subprocess.CompletedProcess([], 1, "", "missing Python browser"),
            ]
            with (
                patch.object(smoke.shutil, "which", return_value="node"),
                patch.object(smoke.subprocess, "run", side_effect=results),
            ):
                with self.assertRaisesRegex(RuntimeError, "Chromium is unavailable for both Node and Python"):
                    smoke._check_browser_dependencies(root)


if __name__ == "__main__":
    unittest.main()
