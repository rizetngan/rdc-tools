import json
import sys
import threading
import time
import unittest
from unittest import mock

import rdc_native_import as m

class TestNativeImport(unittest.TestCase):
    def test_explicit_session_marker_and_cancel(self):
        session = m.NativeImportSession()
        def listen(request, flow, signal, ready, deadline):
            ready.set()
            signal.wait(1)
        with mock.patch.object(m, "supported", return_value=True), mock.patch.object(session, "_listen", side_effect=listen):
            url=session.open("request")
            self.assertTrue(url.startswith(m.GPT_URL+"#rdc-tools-import="))
            self.assertEqual(len(url.rsplit("=",1)[-1]),24)
            self.assertEqual(session.poll("wrong")["ok"],False)
            self.assertEqual(session.poll("request")["native_state"],"waiting")
            session.cancel("wrong")
            self.assertTrue(session.poll("request")["pending"])
            session.cancel("request")
            self.assertFalse(session.poll("request")["ok"])

    def test_result_consumed_once_and_retry_notifies_once(self):
        session=m.NativeImportSession()
        session.request="r"; session.signal=threading.Event(); session.expires=time.monotonic()+600
        session.status="retry"; session.result={"ok":False,"code":"url"}; session.notice=True
        self.assertTrue(session.poll("r")["notify"])
        self.assertFalse(session.poll("r")["notify"])
        session.status="done"; session.result={"ok":True,"count":1,"text":"example@example.test"}
        self.assertFalse(session.poll("r")["pending"])
        self.assertFalse(session.poll("r")["ok"])

    def test_unsupported_no_session(self):
        with mock.patch.object(m, "supported", return_value=False):
            s=m.NativeImportSession()
            with self.assertRaises(ValueError): s.open("request")
            self.assertIsNone(s.request)

    def test_capture_only_validated_metadata(self):
        class Child:
            returncode=0
            def __init__(self, payload): self.payload=payload
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def communicate(self,timeout=None): return json.dumps(self.payload).encode(), b""
        with mock.patch("rdc_native_import.subprocess.Popen",return_value=Child({"ok":True,"browser":"chrome","emails":["one@example.test","two@example.test"]})):
            r=m._capture("dummy",threading.Event())
            self.assertEqual(r["count"],2); self.assertEqual(r["browser"],"Chrome")
        with mock.patch("rdc_native_import.subprocess.Popen",return_value=Child({"ok":True,"browser":"chrome","emails":["password", "one@example.test"]})):
            self.assertFalse(m._capture("dummy",threading.Event())["ok"])
        with mock.patch("rdc_native_import.subprocess.Popen",return_value=Child({"ok":True,"browser":"unknown","emails":["one@example.test"]})):
            self.assertFalse(m._capture("dummy",threading.Event())["ok"])
        signal=threading.Event(); signal.set()
        with mock.patch("rdc_native_import.subprocess.Popen") as call:
            self.assertFalse(m._capture("dummy",signal)["ok"]); call.assert_not_called()

if __name__=="__main__": unittest.main()
