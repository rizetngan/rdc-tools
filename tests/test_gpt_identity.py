import tempfile,unittest
from pathlib import Path
from rdc_gpt_identity import GPTIdentityStore,identity_label

class GPTIdentityTests(unittest.TestCase):
    def test_persistent_confirmed_identity_and_duplicate_guard(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"gpt-identities.json"
            original=Path(root)/"gpt-connections.json"
            original.write_text("legacy association")
            s=GPTIdentityStore(path)
            unknown=s.enrich([{"label":"old alias"}])[0]
            self.assertFalse(unknown["identity"])
            s.confirm("old alias","gpt@example.test","Personal",True)
            reopened=GPTIdentityStore(path)
            self.assertEqual(reopened.enrich([{"label":"old alias"}])[0]["display"],"gpt@example.test / Personal")
            with self.assertRaises(ValueError):
                reopened.validate("second alias","gpt@example.test","personal",True)
            self.assertEqual(original.read_text(),"legacy association")
            self.assertEqual(identity_label("gpt@example.test"),"gpt@example.test")
