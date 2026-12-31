import unittest
from rdc_preview import PreviewCore,DEMO_ID

class PreviewTests(unittest.TestCase):
    def test_demo_never_operates_device(self):
        p=PreviewCore()
        self.assertEqual(p.overview()["runtime"]["device_id"],DEMO_ID)
        self.assertTrue(p.overview()["runtime"]["external"])
        self.assertFalse(p.start()["ok"])
        self.assertFalse(p.stop()["ok"])
        self.assertFalse(p.activate_device(DEMO_ID)["ok"])
        self.assertIn("演示",p.fetch_official_quota()["reason"])
