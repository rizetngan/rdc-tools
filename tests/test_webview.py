import unittest
from unittest.mock import MagicMock
from rdc_webview import runtime_version, version_present

class RuntimeCheck(unittest.TestCase):
    def test_valid_version_only(self):
        for value in ("", None, "0.0.0.0", "invalid", "1.2", "-1.2.3.4"):
            self.assertFalse(version_present(value))
        self.assertTrue(version_present("132.0.2957.9"))

    def test_machine_missing_user_runtime_found(self):
        reg=MagicMock()
        reg.OpenKey.side_effect=[OSError("missing"), MagicMock()]
        reg.QueryValueEx.return_value=("132.0.2957.9", 1)
        self.assertEqual(runtime_version(reg), "132.0.2957.9")

    def test_all_missing(self):
        reg=MagicMock()
        reg.OpenKey.side_effect=OSError("missing")
        self.assertIsNone(runtime_version(reg))
