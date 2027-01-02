import tempfile
import unittest
from pathlib import Path
from rdc_instance import InstanceLock

class InstanceTests(unittest.TestCase):
    def test_lock_and_show(self):
        with tempfile.TemporaryDirectory() as d:
            a=InstanceLock(Path(d));b=InstanceLock(Path(d))
            self.assertTrue(a.acquire())
            try:
                self.assertFalse(b.acquire())
                b.request_show()
                self.assertTrue(a.poll_show())
                self.assertFalse(a.poll_show())
            finally:
                b.release()
                a.release()
            self.assertTrue(b.acquire())
            b.release()
