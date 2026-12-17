"""HAR export tests for request-history records."""

import copy
import unittest

from mockdock.request_history_har import request_history_to_har
from mockdock.redaction import REDACTED_VALUE
from mockdock.har_import.parser import parse_har


class RequestHistoryHarTest(unittest.TestCase):
    def test_exports_har_12_and_redacts_nested_values_without_mutating_records(self):
        records = [
            {
                "timestamp": "2026-12-17T12:34:56.789+00:00",
                "method": "post",
                "path": "/api/items",
                "query": {
                    "tag": ["first", "second"],
                    "access_token": ["query-secret-1", "query-secret-2"],
                },
                "headers": {
                    "Content-Type": "application/json",
                    "Authorization": "request-header-secret",
                    "X-Trace": "trace-id",
                },
                "body_type": "json",
                "body": {
                    "name": "Ada",
                    "credentials": {"password": "request-body-secret"},
                },
                "status": 201,
                "response_details": {
                    "status": 201,
                    "headers": {
                        "Content-Type": "application/json",
                        "X-API-Key": "response-header-secret",
                    },
                    "body_type": "json",
                    "body_exists": True,
                    "body": {
                        "item": {"id": 7, "sessionToken": "response-body-secret"}
                    },
                },
            }
        ]
        original = copy.deepcopy(records)

        har = request_history_to_har(records, "http://127.0.0.1:8080")

        self.assertEqual(records, original)
        self.assertEqual(har["log"]["version"], "1.2")
        entry = har["log"]["entries"][0]
        request = entry["request"]
        self.assertEqual(entry["startedDateTime"], "2026-12-17T12:34:56.789+00:00")
        self.assertEqual(request["url"], "http://127.0.0.1:8080/api/items?tag=first&tag=second&access_token=%5B%E5%B7%B2%E8%84%B1%E6%95%8F%5D")
        self.assertEqual(
            request["queryString"],
            [
                {"name": "tag", "value": "first"},
                {"name": "tag", "value": "second"},
                {"name": "access_token", "value": REDACTED_VALUE},
            ],
        )
        self.assertIn(
            {"name": "Authorization", "value": REDACTED_VALUE},
            request["headers"],
        )
        self.assertEqual(request["postData"]["mimeType"], "application/json")
        self.assertNotIn("request-body-secret", request["postData"]["text"])
        self.assertIn(REDACTED_VALUE, request["postData"]["text"])

        response = entry["response"]
        self.assertEqual(response["status"], 201)
        self.assertEqual(response["content"]["mimeType"], "application/json")
        self.assertNotIn("response-header-secret", str(response["headers"]))
        self.assertNotIn("response-body-secret", response["content"]["text"])
        self.assertEqual(request["cookies"], [])
        self.assertEqual(response["cookies"], [])
        imported = parse_har(har)
        self.assertTrue(imported[0]["selectable"])
        self.assertEqual(imported[0]["response_body"]["item"]["id"], 7)

    def test_redacts_query_in_saved_path_and_har_header_lists(self):
        record = {
            "timestamp": "2026-12-17T12:34:56Z",
            "method": "GET",
            "path": "/api/items?tag=first&access_token=path-secret&access_token=second-secret",
            "headers": [
                {"name": "Authorization", "value": "request-header-secret"},
                {"name": "Accept", "value": "application/json"},
            ],
            "response_details": {
                "status": 200,
                "headers": [
                    {"name": "Content-Type", "value": "application/json"},
                    {"name": "Set-Cookie", "value": "session=response-cookie-secret"},
                ],
                "body": {"accessToken": "legacy-response-secret", "ok": True},
            },
        }

        entry = request_history_to_har([record], "https://mock.example")["log"]["entries"][0]

        self.assertEqual(
            entry["request"]["url"],
            "https://mock.example/api/items?tag=first&access_token=%5B%E5%B7%B2%E8%84%B1%E6%95%8F%5D",
        )
        self.assertEqual(
            entry["request"]["queryString"],
            [
                {"name": "tag", "value": "first"},
                {"name": "access_token", "value": REDACTED_VALUE},
            ],
        )
        self.assertIn(
            {"name": "Authorization", "value": REDACTED_VALUE},
            entry["request"]["headers"],
        )
        self.assertNotIn("response-cookie-secret", str(entry["response"]["headers"]))
        self.assertNotIn("legacy-response-secret", entry["response"]["content"]["text"])
        self.assertIn(REDACTED_VALUE, entry["response"]["content"]["text"])
        self.assertTrue(parse_har({"log": {"version": "1.2", "entries": [entry]}})[0]["selectable"])

    def test_preserves_saved_non_json_bodies_and_represents_missing_response(self):
        records = [
            {
                "timestamp": "2026-12-17T00:00:00Z",
                "method": "PUT",
                "path": "/plain",
                "query": {},
                "headers": {"Content-Type": "text/plain"},
                "body_type": "text",
                "body": "name=Ada\npassword=[已脱敏]",
            }
        ]

        entry = request_history_to_har(records, "https://mock.example")['log']['entries'][0]

        self.assertEqual(entry["request"]["postData"]["text"], "name=Ada\npassword=[已脱敏]")
        self.assertEqual(entry["response"]["status"], 0)
        self.assertEqual(entry["response"]["headers"], [])
        self.assertNotIn("text", entry["response"]["content"])
        self.assertEqual(entry["response"]["cookies"], [])

    def test_exports_non_json_response_body_as_saved_text(self):
        record = {
            "timestamp": "2026-12-17T00:00:00Z",
            "method": "GET",
            "path": "/plain",
            "query": {},
            "headers": {},
            "body_type": "none",
            "body": None,
            "response_details": {
                "status": 200,
                "headers": {"Content-Type": "text/plain"},
                "body_type": "text",
                "body_exists": True,
                "body": "hello\npassword=[已脱敏]",
            },
        }

        response = request_history_to_har([record], "https://mock.example")['log']['entries'][0]['response']

        self.assertEqual(response["content"]["mimeType"], "text/plain")
        self.assertEqual(response["content"]["text"], "hello\npassword=[已脱敏]")

    def test_redacts_sensitive_fields_in_legacy_text_bodies(self):
        record = {
            "timestamp": "2026-12-17T00:00:00Z",
            "method": "POST",
            "path": "/plain",
            "headers": {"Content-Type": "application/x-www-form-urlencoded"},
            "body_type": "text",
            "body": "access_token=request-secret&name=Ada",
            "response_details": {
                "status": 200,
                "headers": {"Content-Type": "text/plain"},
                "body": "password=response-secret\nname=Ada",
            },
        }

        entry = request_history_to_har([record], "https://mock.example")["log"]["entries"][0]

        request_text = entry["request"]["postData"]["text"]
        response_text = entry["response"]["content"]["text"]
        self.assertNotIn("request-secret", request_text)
        self.assertIn("access_token=%5B%E5%B7%B2%E8%84%B1%E6%95%8F%5D", request_text)
        self.assertNotIn("response-secret", response_text)
        self.assertIn("password=[已脱敏]", response_text)
        self.assertIn("name=Ada", response_text)
        self.assertEqual(entry["response"]["content"]["mimeType"], "text/plain")
        self.assertTrue(parse_har({"log": {"version": "1.2", "entries": [entry]}})[0]["selectable"])


if __name__ == "__main__":
    unittest.main()
