"""Regression tests for the standalone response-sequence smoke runner."""

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from importlib.metadata import PackageNotFoundError
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import smoke_response_sequence as smoke


class ResponseSequenceSmokeTest(unittest.TestCase):
    def test_prepare_playwright_reuses_the_bundled_driver_without_npm(self):
        with tempfile.TemporaryDirectory() as directory:
            driver_path = Path(directory) / "playwright" / "driver" / "package"
            driver_path.mkdir(parents=True)
            (driver_path / "index.js").write_text("module.exports = {};", encoding="utf-8")
            installed = Mock()
            installed.version = "unpublished-python-version"
            installed.locate_file.return_value = driver_path

            with (
                patch.object(smoke.shutil, "which", return_value="/usr/bin/node") as which,
                patch.object(smoke, "distribution", return_value=installed),
                patch.object(smoke.subprocess, "run") as run,
                patch.dict(smoke.os.environ, {"MOCKDOCK_PLAYWRIGHT_MODULE": "stale"}),
            ):
                node, environment = smoke.prepare_playwright()

            self.assertEqual(node, "/usr/bin/node")
            self.assertEqual(
                environment["MOCKDOCK_PLAYWRIGHT_MODULE"], str(driver_path.resolve())
            )
            which.assert_called_once_with("node")
            installed.locate_file.assert_called_once_with("playwright/driver/package")
            run.assert_not_called()

    def test_prepare_playwright_reports_missing_node(self):
        with patch.object(smoke.shutil, "which", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "Node.js is required"):
                smoke.prepare_playwright()

    def test_prepare_playwright_reports_missing_python_package(self):
        with (
            patch.object(smoke.shutil, "which", return_value="/usr/bin/node"),
            patch.object(smoke, "distribution", side_effect=PackageNotFoundError),
        ):
            with self.assertRaisesRegex(RuntimeError, "python -m pip install playwright"):
                smoke.prepare_playwright()

    def test_prepare_playwright_reports_missing_bundled_driver(self):
        with tempfile.TemporaryDirectory() as directory:
            installed = Mock()
            installed.locate_file.return_value = Path(directory) / "missing-driver"
            with (
                patch.object(smoke.shutil, "which", return_value="/usr/bin/node"),
                patch.object(smoke, "distribution", return_value=installed),
            ):
                with self.assertRaisesRegex(RuntimeError, "JavaScript driver is missing"):
                    smoke.prepare_playwright()

    def test_http_sequence_and_route_isolation_with_a_real_service(self):
        with tempfile.TemporaryDirectory() as directory:
            spec_path = Path(directory) / "openapi.yaml"
            log_path = Path(directory) / "mockdock.log"
            spec_path.write_text(smoke.RETRY_SPEC, encoding="utf-8")
            process, base_url = smoke.start_server(spec_path, log_path)
            try:
                smoke.prepare_variants_and_companion_sequence(base_url)
                smoke.configure_sequence(
                    base_url,
                    smoke.RETRY_ROUTE,
                    [
                        {"variant_id": "temporarily-unavailable", "repeat": 2},
                        {"variant_id": "completed", "repeat": 1},
                    ],
                )
                with redirect_stdout(io.StringIO()):
                    smoke.verify_http_sequence(base_url)
                smoke.assert_state(
                    base_url,
                    smoke.PAYMENT_ROUTE,
                    {"current_step": 2, "total_requests": 2, "completed": True},
                )
            finally:
                smoke.stop_server(process)
            self.assertIsNotNone(process.poll())
        self.assertFalse(spec_path.exists())

    def test_main_cleans_up_real_service_and_keeps_browser_failure_evidence(self):
        started = []
        screenshots = []
        start_server = smoke.start_server
        stderr = io.StringIO()

        def remember_server(spec_path, log_path):
            process, base_url = start_server(spec_path, log_path)
            started.append((process, spec_path))
            return process, base_url

        def fail_browser(node, environment, base_url, screenshot_path):
            screenshot_path.write_bytes(b"browser failure evidence")
            screenshots.append(screenshot_path)
            raise RuntimeError("intentional browser failure")

        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(smoke.tempfile, "gettempdir", return_value=directory),
                patch.object(smoke, "prepare_playwright", return_value=("node", {})),
                patch.object(smoke, "start_server", side_effect=remember_server),
                patch.object(smoke, "run_browser_smoke", side_effect=fail_browser),
                redirect_stderr(stderr),
            ):
                self.assertEqual(smoke.main(), 1)

            self.assertEqual(len(started), 1)
            process, spec_path = started[0]
            self.assertIsNotNone(process.poll())
            self.assertFalse(spec_path.parent.exists())
            self.assertEqual(len(screenshots), 1)
            artifact_directories = list(
                Path(directory).glob("mockdock-response-sequence-artifacts-*")
            )
            self.assertEqual(len(artifact_directories), 1)
            artifact_directory = artifact_directories[0]
            self.assertTrue((artifact_directory / "response-sequence.png").is_file())
            self.assertTrue((artifact_directory / "http-sequence.log").is_file())
            self.assertTrue((artifact_directory / "http-sequence.jsonl").is_file())
            self.assertTrue((artifact_directory / "openapi.yaml").is_file())
            self.assertTrue((artifact_directory / "mockdock.log").is_file())
            self.assertEqual(screenshots[0].read_bytes(), b"browser failure evidence")
            self.assertIn("intentional browser failure", stderr.getvalue())
            self.assertIn("Mockdock server log:", stderr.getvalue())
            self.assertIn("Browser screenshot retained at:", stderr.getvalue())
            self.assertIn("HTTP sequence evidence retained at:", stderr.getvalue())
            self.assertIn("Artifacts retained at:", stderr.getvalue())

    def test_run_browser_smoke_invokes_node_once_and_persists_output(self):
        with tempfile.TemporaryDirectory() as directory:
            screenshot_path = Path(directory) / "response-sequence.png"
            stage_paths = [
                screenshot_path.with_name("response-sequence-saved-configuration.png"),
                screenshot_path.with_name("response-sequence-request-progress.png"),
                screenshot_path.with_name("response-sequence-reset.png"),
            ]
            result = Mock(returncode=0, stdout="browser pass\n", stderr="")

            def run_browser(*args, **kwargs):
                screenshot_path.write_bytes(b"complete")
                for path in stage_paths:
                    path.write_bytes(b"stage")
                return result

            with patch.object(smoke.subprocess, "run", side_effect=run_browser) as run:
                self.assertEqual(
                    smoke.run_browser_smoke(
                        "node",
                        {},
                        "http://127.0.0.1:1234",
                        screenshot_path,
                    ),
                    0,
                )

            run.assert_called_once()
            self.assertEqual(
                (screenshot_path.parent / "browser.stdout.log").read_text(
                    encoding="utf-8"
                ),
                "browser pass\n",
            )


if __name__ == "__main__":
    unittest.main()
