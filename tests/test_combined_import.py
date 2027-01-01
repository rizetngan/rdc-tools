import unittest
from rdc_combined_import import validated_read
class TestCombinedImport(unittest.TestCase):
    def payload(self):
        return {"ok":True,"browser":"ego","identity":{"email":"gpt@example.test","workspace":"","workspace_visible":False},"emails":["rdc@example.test"],"identity_only":False}
    def test_receipt(self):
        result=validated_read(self.payload(),"ego")
        self.assertEqual(result["count"],1)
        self.assertEqual(result["identity"]["email"],"gpt@example.test")
    def test_different_browser_rejected(self):
        with self.assertRaises(ValueError):validated_read(self.payload(),"chrome")
    def test_identity_only_does_not_claim_associations(self):
        p=self.payload();p["identity_only"]=True
        with self.assertRaises(ValueError):validated_read(p,"ego")
        p["emails"]=[]
        result=validated_read(p,"ego")
        self.assertTrue(result["identity_only"]);self.assertEqual(result["count"],0)
    def test_invalid_identity_rejected(self):
        p=self.payload();p["identity"]["workspace_visible"]=True
        with self.assertRaises(ValueError):validated_read(p,"ego")
    def test_invalid_list_rejected(self):
        p=self.payload();p["emails"]=["not-email"]
        with self.assertRaises(ValueError):validated_read(p,"ego")
if __name__=="__main__": unittest.main()
