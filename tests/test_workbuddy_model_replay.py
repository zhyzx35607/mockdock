"""Contract tests for WorkBuddy model/scenario state and safe replays."""

import json
import tempfile
import unittest
from pathlib import Path

from mockdock.redaction import REDACTED_VALUE
from mockdock.workbuddy import WorkBuddyStore


class WorkBuddyModelReplayTest(unittest.TestCase):
    def test_state_exposes_models_and_update_changes_selected_values(self):
        with tempfile.TemporaryDirectory() as directory:
            store = WorkBuddyStore(Path(directory) / "workbuddy.json")

            initial = store.get_state()
            self.assertIsInstance(initial, dict)
            self.assertTrue(
                {"models", "selected_model", "scenario", "scenarios"}.issubset(
                    initial
                )
            )
            self.assertIsInstance(initial["models"], (list, dict))
            self.assertIsInstance(initial["scenarios"], (list, dict))

            selected_model = self._option_value(
                initial["models"], initial["selected_model"], ("id", "value", "name", "model")
            )
            selected_scenario = self._option_value(
                initial["scenarios"], initial["scenario"], ("id", "value", "name", "scenario")
            )
            store.update(model=selected_model)
            model_updated = store.get_state()
            self.assertEqual(model_updated["selected_model"], selected_model)
            self.assertEqual(model_updated["scenario"], initial["scenario"])

            store.update(scenario=selected_scenario)

            updated = store.get_state()
            self.assertEqual(updated["selected_model"], selected_model)
            self.assertEqual(updated["scenario"], selected_scenario)
            persisted = WorkBuddyStore(Path(directory) / "workbuddy.json").get_state()
            self.assertEqual(persisted["selected_model"], selected_model)
            self.assertEqual(persisted["scenario"], selected_scenario)

            aliased = store.update(scenario="rate-limit")
            self.assertEqual(aliased["scenario"], "rate_limit")

    def test_record_redacts_and_persists_replays_and_exports_json(self):
        secret_values = (
            "authorization-secret-sentinel",
            "api-key-secret-sentinel",
            "query-token-secret-sentinel",
            "password-secret-sentinel",
            "url-user-secret-sentinel",
            "url-pass-secret-sentinel",
            "url-query-secret-sentinel",
            "url-fragment-secret-sentinel",
            "request-uri-user-secret-sentinel",
            "request-uri-pass-secret-sentinel",
            "request-uri-query-secret-sentinel",
            "request-uri-fragment-secret-sentinel",
        )
        entry = {
            "id": "replay-1",
            "method": "POST",
            "path": "/orders",
            "request_url": (
                "https://url-user-secret-sentinel:url-pass-secret-sentinel@"
                "example.test/callback?access_token=url-query-secret-sentinel"
                "#access_token=url-fragment-secret-sentinel"
            ),
            "request_uri": (
                "https://request-uri-user-secret-sentinel:"
                "request-uri-pass-secret-sentinel@example.test/callback"
                "?access_token=request-uri-query-secret-sentinel"
                "#access_token=request-uri-fragment-secret-sentinel"
            ),
            "headers": {
                "Authorization": secret_values[0],
                "X-Api-Key": secret_values[1],
                "Content-Type": "application/json",
            },
            "query": {"access_token": secret_values[2], "page": "2"},
            "body": {"password": secret_values[3], "customer": "Ada"},
        }

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "workbuddy.json"
            store = WorkBuddyStore(path)
            store.record(entry)

            reloaded = WorkBuddyStore(path)
            replays = reloaded.list_replays()
            self.assertEqual(len(replays), 1)
            encoded_replays = json.dumps(replays, ensure_ascii=False)
            persisted = path.read_text(encoding="utf-8")
            exported = reloaded.export_replays()
            self.assertIsInstance(exported, str)
            decoded_export = json.loads(exported)
            encoded_export = json.dumps(decoded_export, ensure_ascii=False)

            for secret in secret_values:
                self.assertNotIn(secret, encoded_replays)
                self.assertNotIn(secret, persisted)
                self.assertNotIn(secret, encoded_export)

            self.assertIn(REDACTED_VALUE, encoded_replays)
            self.assertIn("Ada", encoded_replays)
            self.assertIn("https://example.test/callback", encoded_replays)
            self.assertNotIn("#", replays[0]["request_url"])
            self.assertNotIn("#", replays[0]["request_uri"])
            self.assertIn("https://example.test/callback", replays[0]["request_uri"])

    @staticmethod
    def _option_value(options, selected, value_keys):
        """Choose an available value, preferring a different selection."""
        values = []
        if isinstance(options, dict):
            values.extend(options.keys())
        else:
            for option in options:
                if isinstance(option, dict):
                    value = next(
                        (option[key] for key in value_keys if key in option), None
                    )
                    if value is not None:
                        values.append(value)
                else:
                    values.append(option)

        if selected in values:
            return next((value for value in values if value != selected), selected)
        return values[0] if values else selected


if __name__ == "__main__":
    unittest.main()
