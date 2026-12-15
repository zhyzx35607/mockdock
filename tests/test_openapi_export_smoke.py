"""CLI smoke tests for exporting mock routes as an OpenAPI document."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).parents[1]


def _write_spec(path: Path) -> None:
    spec = {
        "openapi": "3.0.3",
        "info": {"title": "源接口", "version": "2.4.0"},
        "paths": {
            "/widgets/{widget_id}": {
                "get": {
                    "summary": "查询部件",
                    "parameters": [
                        {
                            "name": "widget_id",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                            "example": "w-1",
                        },
                        {
                            "name": "include_details",
                            "in": "query",
                            "schema": {"type": "boolean"},
                            "example": True,
                        },
                    ],
                    "responses": {
                        "200": {
                            "description": "查询成功",
                            "content": {
                                "application/json": {
                                    "example": {
                                        "id": "w-1",
                                        "name": "蓝色部件",
                                    }
                                }
                            },
                        }
                    },
                },
                "post": {
                    "summary": "更新部件",
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "example": {"name": "新部件", "enabled": True}
                            }
                        },
                    },
                    "responses": {
                        "201": {
                            "description": "更新成功",
                            "content": {
                                "application/json": {
                                    "example": {"id": "w-1", "updated": True}
                                }
                            },
                        }
                    },
                },
            }
        },
    }
    path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")


def _run_export(spec_path: Path, output: str, *options: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "mockdock",
            "--spec",
            str(spec_path),
            "--export-openapi",
            output,
            *options,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


class OpenAPIExportSmokeTest(unittest.TestCase):
    def test_file_export_preserves_routes_parameters_request_body_and_responses(self):
        with tempfile.TemporaryDirectory() as directory:
            scratch = Path(directory)
            spec_path = scratch / "source.json"
            output_path = scratch / "exported.json"
            _write_spec(spec_path)

            result = _run_export(
                spec_path,
                str(output_path),
                "--title",
                "Mockdock 部件 API",
                "--version",
                "9.8.7",
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output_path.exists())
            document = json.loads(output_path.read_text(encoding="utf-8"))

        self.assertTrue(document["openapi"].startswith("3."))
        self.assertEqual(
            document["info"],
            {"title": "Mockdock 部件 API", "version": "9.8.7"},
        )
        path_item = document["paths"]["/widgets/{widget_id}"]

        get_operation = path_item["get"]
        self.assertEqual(get_operation["summary"], "查询部件")
        parameters = {
            (parameter["name"], parameter["in"]): parameter
            for parameter in get_operation["parameters"]
        }
        self.assertTrue(parameters[("widget_id", "path")]["required"])
        self.assertEqual(parameters[("widget_id", "path")]["example"], "w-1")
        self.assertEqual(parameters[("include_details", "query")]["example"], True)
        self.assertEqual(
            get_operation["responses"]["200"]["content"]["application/json"]["example"],
            {"id": "w-1", "name": "蓝色部件"},
        )

        post_operation = path_item["post"]
        self.assertEqual(
            post_operation["requestBody"]["content"]["application/json"]["example"],
            {"name": "新部件", "enabled": True},
        )
        self.assertEqual(
            post_operation["responses"]["201"]["content"]["application/json"]["example"],
            {"id": "w-1", "updated": True},
        )

    def test_stdout_export_is_directly_parseable_and_inherits_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            spec_path = Path(directory) / "source.json"
            _write_spec(spec_path)

            result = _run_export(spec_path, "-")

        self.assertEqual(result.returncode, 0, result.stderr)
        document = json.loads(result.stdout)
        self.assertEqual(document["info"], {"title": "源接口", "version": "2.4.0"})
        self.assertIn("/widgets/{widget_id}", document["paths"])
        self.assertEqual(result.stderr, "")


if __name__ == "__main__":
    unittest.main()
