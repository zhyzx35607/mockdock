import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mockdock.acceptance_cases import load_cases, run_cases, save_cases


class _FakeResponse(io.BytesIO):
    def __init__(self, status, body, headers=None):
        super().__init__(json.dumps(body, ensure_ascii=False).encode("utf-8"))
        self.status = status
        self.headers = headers or {"Content-Type": "application/json"}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class AcceptanceCasesTest(unittest.TestCase):
    def test_save_and_load_cases_preserves_chinese_json(self):
        cases = [
            {
                "name": "中文用例",
                "request": {"method": "POST", "path": "/items", "body": {"标题": "你好"}},
                "expected": {"status": 201, "body": {"created": True}},
            }
        ]
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "nested" / "cases.json"

            saved = save_cases(path, cases)
            loaded = load_cases(path)

            self.assertEqual(saved, cases)
            self.assertEqual(loaded, cases)
            self.assertIn("你好", path.read_text(encoding="utf-8"))

    def test_validation_errors_are_clear_and_chinese(self):
        with self.assertRaisesRegex(ValueError, "expected.status"):
            save_cases(
                "unused.json",
                [{"name": "坏状态", "request": {"method": "GET", "path": "/"}, "expected": {"status": True}}],
            )

    def test_run_cases_compares_recursive_object_subsets(self):
        cases = [
            {
                "name": "对象子集匹配",
                "request": {
                    "method": "get",
                    "path": "/items",
                    "query": {"词": "你好 世界", "tag": ["a", "b"]},
                },
                "expected": {"status": 200, "body": {"item": {"id": 1}}},
            }
        ]
        response = _FakeResponse(200, {"item": {"id": 1, "extra": True}, "extra": "ignored"})

        with patch("mockdock.acceptance_cases.urlopen", return_value=response) as open_url:
            result = run_cases("http://localhost:8000/", cases)

        self.assertTrue(result["passed"])
        self.assertEqual(result["results"][0]["differences"], [])
        self.assertEqual(
            result["results"][0]["request"],
            {
                "method": "GET",
                "url": "http://localhost:8000/items?%E8%AF%8D=%E4%BD%A0%E5%A5%BD+%E4%B8%96%E7%95%8C&tag=a&tag=b",
            },
        )
        self.assertEqual(open_url.call_args.kwargs["timeout"], 10)

    def test_run_cases_reports_status_and_exact_array_differences(self):
        cases = [
            {
                "name": "字段差异",
                "request": {"method": "GET", "path": "/items"},
                "expected": {
                    "status": 201,
                    "body": {"name": "expected", "missing": True, "items": [1, 2]},
                },
            }
        ]
        response = _FakeResponse(200, {"name": "actual", "items": [1, 2, 3]})

        with patch("mockdock.acceptance_cases.urlopen", return_value=response):
            result = run_cases("http://localhost:8000", cases)

        self.assertFalse(result["passed"])
        self.assertEqual(
            [difference["path"] for difference in result["results"][0]["differences"]],
            ["$.status", "$.body.name", "$.body.missing", "$.body.items"],
        )
        self.assertEqual(result["results"][0]["differences"][2]["actual"], None)


if __name__ == "__main__":
    unittest.main()
