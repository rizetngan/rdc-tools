import unittest
from rdc_startup import hide_on_login

class StartupMinimizedTests(unittest.TestCase):
    def test_legacy_and_manual_launch(self):
        self.assertTrue(hide_on_login(True, {}))
        self.assertFalse(hide_on_login(False, {}))
        self.assertFalse(hide_on_login(False, {"startup_minimized":True}))
    def test_login_toggle(self):
        self.assertTrue(hide_on_login(True, {"startup_minimized":True}))
        self.assertFalse(hide_on_login(True, {"startup_minimized":False}))
        self.assertFalse(hide_on_login(False, {"startup_minimized":False}))
