"""Validation and redaction tests for request-history replay helpers."""

import unittest

from mockdock.request_history_replay import (
    RequestReplayError,
    prepare_request_replay,
    redact_replay_body,
)
from mockdock.redaction import REDACTED_VALUE


class RequestHistoryReplayTest(unittest.TestCase):
    def setUp(self):
        self.source = {
            "method": "POST",
            "path": "/api/items",
            "query": {},
            "headers": {"Content-Type": "text/plain"},
            "body": "original body",
        }

    def test_rejects_dot_segments_and_ambiguous_encoded_paths(self):
        invalid_paths = (
            "/api/./items",
            "/api/../_mockdock/request-log",
            "/%2e%2e/_mockdock/request-log",
            "/api/.%2E/items",
            "/api%2f..%2fitems",
            "/api/%5c..%5citems",
            "/api/%0d%0aX-Test:value",
            "/api/%7fitems",
            "/api/%zz/items",
            "/api/%",
        )
        for path in invalid_paths:
            with self.subTest(path=path):
                with self.assertRaises(RequestReplayError):
                    prepare_request_replay(self.source, {"path": path})

    def test_rejects_double_encoded_path_controls_and_admin_route(self):
        for path in ("/api/%250ditems", "/api/%255citems", "/%255fmockdock/request-log"):
            with self.subTest(path=path):
                with self.assertRaises(RequestReplayError):
                    prepare_request_replay(self.source, {"path": path})

    def test_edited_json_null_is_encoded_as_json_null(self):
        request = prepare_request_replay(self.source, {"body": None})

        self.assertEqual(request["body"], None)
        self.assertEqual(request["body_type"], "json")
        self.assertEqual(request["body_bytes"], b"null")

    def test_explicit_none_body_type_sends_no_body(self):
        request = prepare_request_replay(
            self.source,
            {"body": None, "body_type": "none"},
        )

        self.assertEqual(request["body_type"], "none")
        self.assertEqual(request["body_bytes"], b"")

    def test_unedited_source_without_body_remains_bodyless(self):
        source = {**self.source, "body": None}

        request = prepare_request_replay(source, {})

        self.assertEqual(request["body_type"], "none")
        self.assertEqual(request["body_bytes"], b"")

    def test_redacts_sensitive_fields_in_text_json(self):
        body = '{"token":"text-secret","profile":{"password":"nested-secret"},"name":"Ada"}'

        redacted = redact_replay_body(body, "text")

        self.assertNotIn("text-secret", redacted)
        self.assertNotIn("nested-secret", redacted)
        self.assertIn(REDACTED_VALUE, redacted)
        self.assertIn('"name":"Ada"', redacted)

    def test_redacts_json_style_sensitive_fields_embedded_in_text(self):
        body = 'event payload={"apiKey":"inline-secret","name":"Ada"} received'

        redacted = redact_replay_body(body, "text")

        self.assertNotIn("inline-secret", redacted)
        self.assertIn(REDACTED_VALUE, redacted)
        self.assertIn('"name":"Ada"', redacted)

    def test_redacts_nested_sensitive_json_embedded_in_text(self):
        body = 'event payload={"token":{"value":"nested-inline-secret"}} received'

        redacted = redact_replay_body(body, "text")

        self.assertNotIn("nested-inline-secret", redacted)
        self.assertIn(REDACTED_VALUE, redacted)


if __name__ == "__main__":
    unittest.main()
