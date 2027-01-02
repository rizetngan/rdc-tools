import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from rdc_connections import ConnectionRecords, normalize_email
from rdc_focus import bring_back, should_return


class ConnectionRecordTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "gpt-connections.json"
        self.records = ConnectionRecords(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_confirm_required(self):
        with self.assertRaises(ValueError):
            self.records.set("a@example.test", "verified_manual", "Work")
        self.assertEqual(self.records.snapshot("a@example.test")["state"], "unknown")
        self.assertFalse(self.path.exists())

    def test_metadata_only_and_reopen(self):
        self.records.set("A@example.test", "verified_manual", "Work", True)
        reopened = ConnectionRecords(self.path)
        result = reopened.snapshot("a@example.test")
        self.assertEqual(result["state"], "verified_manual")
        self.assertEqual(result["label"], "Work")
        self.assertTrue(result["checked_at"])
        self.assertEqual(reopened.snapshot("b@example.test")["state"], "unknown")

    def test_explicit_delete_only_target(self):
        self.records.set("a@example.test", "verified_manual", "A", True)
        self.records.set("b@example.test", "not_connected", "B")
        self.records.forget("a@example.test")
        again = ConnectionRecords(self.path)
        self.assertEqual(again.snapshot("a@example.test")["state"], "unknown")
        self.assertEqual(again.snapshot("b@example.test")["state"], "not_connected")

    def test_no_false_confirmation_and_failed_write_is_atomic(self):
        self.records.set("a@example.test", "not_connected")
        with patch.object(self.records, "_save", side_effect=OSError("fixture")):
            with self.assertRaises(OSError):
                self.records.set("a@example.test", "verified_manual", confirmed=True)
        self.assertEqual(self.records.snapshot("a@example.test")["state"], "not_connected")
        self.assertEqual(ConnectionRecords(self.path).snapshot("a@example.test")["state"], "not_connected")

    def test_email_validation_and_unknown_status(self):
        for bad in ("bad", "../a@example", "a b@example.com", "a@@example.com"):
            with self.assertRaises(ValueError):
                normalize_email(bad)
        with self.assertRaises(ValueError):
            self.records.set("a@example.test", "automatic_verified")


class FocusTests(unittest.TestCase):
    def test_only_user_initiated_verified_success(self):
        self.assertTrue(should_return(True, {"official_ok": True}))
        for interactive, result in [(False, {"official_ok": True}), (True, {"official_ok": False}),
                                    (True, {"official_ok": True, "stale": True}),
                                    (True, {"official_ok": True, "demo": True})]:
            self.assertFalse(should_return(interactive, result))

    def test_preserve_window_size_and_handle_focus_denials(self):
        window = Mock()
        window.native.WindowState = "Maximized"
        bring_back(window, platform="other")
        window.show.assert_called_once()
        window.restore.assert_not_called()
        window.native.WindowState = "Minimized"
        bring_back(window, platform="other")
        window.restore.assert_called_once()
        window.show.side_effect = OSError("focus denied")
        bring_back(window, platform="other")  # focus failures never invalidate auth
