import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from rdc_connections import ConnectionRecords
from rdc_gpt_import import parse_connection_list, preview_connection_list, apply_connection_list


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "records.json"
        self.records = ConnectionRecords(self.path)
        self.register = Mock(return_value={"ok": True})

    def tearDown(self):
        self.tmp.cleanup()

    def test_valid_list_dedup_case_and_crlf(self):
        self.assertEqual(parse_connection_list("RDC-CONNECTIONS-V1\r\nA+test@example.test\n a+test@example.test\n b@example.test "),
                         ["a+test@example.test", "b@example.test"])

    def test_invalid_list_no_partial_parse(self):
        for bad in ("", "Bearer token\na@example.test", "a@example.test\nhttps://x@y.com",
                    "a@example.test\n{\"token\":\"not an email\"}", "a@example.test; b@example.test",
                    "a@-example.test", "a@foo..test", "a/secret@example.test", "a@example.test\n"*101):
            with self.subTest(bad=bad[:40]), self.assertRaises(ValueError):
                parse_connection_list(bad)

    def test_preview_only(self):
        self.records.set("a@example.test", "not_connected")
        r=preview_connection_list("a@example.test\nb@example.test", ["A@example.test"], self.records)
        self.assertEqual(r,[{"email":"a@example.test","registered":True,"previous_state":"not_connected"},
                            {"email":"b@example.test","registered":False,"previous_state":"unknown"}])
        self.assertEqual(self.records.snapshot("a@example.test")["state"],"not_connected")

    def test_confirm_required_and_label_required(self):
        for label, confirmed in [("GPT", False), ("", True), ("x"*65, True), ("a\nb", True)]:
            with self.assertRaises(ValueError):
                apply_connection_list("b@example.test", [], self.register, self.records,label,confirmed)
        self.register.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_bulk_add_preserve_prior_and_absent(self):
        self.records.set("a@example.test","verified_manual","Existing label",True)
        self.records.set("c@example.test","not_connected","Existing unconnected")
        result=apply_connection_list("a@example.test\nb@example.test", ["a@example.test","c@example.test"], self.register,
                                     self.records,"GPT personal",True)
        self.assertEqual(result,{"ok":True,"count":2,"registered":1})
        self.register.assert_called_once_with("b@example.test")
        reopened=ConnectionRecords(self.path)
        self.assertEqual(reopened.snapshot("a@example.test")["label"],"Existing label")
        self.assertEqual(reopened.snapshot("a@example.test")["imports"][0]["label"],"GPT personal")
        self.assertEqual(reopened.snapshot("b@example.test")["state"],"verified_manual")
        self.assertEqual(reopened.snapshot("c@example.test")["state"],"not_connected")
        apply_connection_list("a@example.test",["a@example.test"],self.register,reopened,"GPT work",True)
        self.assertEqual([r["label"] for r in reopened.snapshot("a@example.test")["imports"]],["GPT work","GPT personal"])
        reopened.set("a@example.test","unknown","")
        self.assertEqual(len(ConnectionRecords(self.path).snapshot("a@example.test")["imports"]),2)

    def test_register_failure_no_false_confirmation(self):
        self.register.return_value={"ok":False}
        with self.assertRaises(ValueError):
            apply_connection_list("a@example.test",[],self.register,self.records,"GPT",True)
        self.assertFalse(self.path.exists())

    def test_atomic_record_save_failure(self):
        self.records.set("a@example.test","not_connected")
        with patch.object(self.records,"_save",side_effect=OSError("fixture")):
            with self.assertRaises(OSError):
                apply_connection_list("a@example.test",["a@example.test"],self.register,self.records,"GPT",True)
        self.assertEqual(ConnectionRecords(self.path).snapshot("a@example.test")["state"],"not_connected")
