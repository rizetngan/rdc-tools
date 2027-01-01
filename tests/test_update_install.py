import hashlib, io, tempfile, unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from rdc_update_install import AppUpdater, download_asset, verify_checksum, SafeRedirect
from rdc_update import BASE

class Response(io.BytesIO):
    def __init__(self,data,length=None):
        super().__init__(data);self.headers={"Content-Length":str(len(data) if length is None else length)}

class UpdateInstallTests(unittest.TestCase):
    def test_checksum_exact_name(self):
        name="RDC-Tools-2.0.0-rc.99-windows-x64-setup.exe"
        self.assertEqual(verify_checksum("a"*64+"  "+name+"\n",name),"a"*64)
        for bad in ("not-a-hash", "a"*64+"  other.exe\n", "a"*64+"  ../"+name):
            with self.assertRaises(ValueError): verify_checksum(bad,name)
    def test_download_size_and_host(self):
        with tempfile.TemporaryDirectory() as d:
            dst=Path(d)/"test.exe";opener=MagicMock();opener.open.return_value=Response(b"fixture")
            h=download_asset(BASE+"/download/v2.0.0/test.exe",dst,10,opener=opener)
            self.assertEqual(h,hashlib.sha256(b"fixture").hexdigest())
            with self.assertRaises(ValueError):download_asset("https://example.test/test.exe",dst,10,opener=opener)
            opener.open.return_value=Response(b"x",11)
            with self.assertRaises(ValueError):download_asset(BASE+"/download/v2.0.0/test.exe",Path(d)/"too-big.exe",10,opener=opener)
            with self.assertRaises(ValueError):SafeRedirect().redirect_request(None,None,302,"",{},"https://evil.test/xyz")
    def test_reject_downgrade_and_wrong_checksum(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);helper=root/"worker.exe";helper.write_bytes(b"fixture")
            c=MagicMock();c.current="2.0.0-rc.16";c.check.return_value={"state":"available","tag":"v2.0.0-rc.17","latest":"2.0.0-rc.17"}
            u=AppUpdater(c,root,helper)
            def fetch(url,path,limit,progress=None):
                if url.endswith(".sha256"):path.write_text("a"*64+"  RDC-Tools-2.0.0-rc.17-windows-x64-setup.exe\n")
                else:path.write_bytes(b"bad")
                return "b"*64
            with patch("rdc_update_install.platform.system",return_value="Windows"),patch.object(u,"available",return_value=True),patch("rdc_update_install.download_asset",side_effect=fetch),patch("rdc_update_install.subprocess.Popen") as pop:
                self.assertFalse(u.prepare("2.0.0-rc.15")["ok"])
                self.assertFalse(u.prepare("2.0.0-rc.17")["ok"])
                self.assertFalse(u.apply()["ok"]);pop.assert_not_called()
    def test_valid_preparation_never_executes(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);helper=root/"worker.exe";helper.write_bytes(b"fixture")
            digest=hashlib.sha256(b"test").hexdigest()
            c=MagicMock();c.current="2.0.0-rc.16";c.check.return_value={"state":"available","tag":"v2.0.0-rc.17","latest":"2.0.0-rc.17"}
            u=AppUpdater(c,root,helper)
            def fetch(url,path,limit,progress=None):
                if url.endswith(".sha256"):path.write_text(digest+"  RDC-Tools-2.0.0-rc.17-windows-x64-setup.exe\n")
                else:path.write_bytes(b"test")
                return digest
            with patch("rdc_update_install.platform.system",return_value="Windows"),patch.object(u,"available",return_value=True),patch("rdc_update_install.download_asset",side_effect=fetch),patch("rdc_update_install.subprocess.Popen") as pop:
                self.assertTrue(u.prepare("2.0.0-rc.17")["ok"]);pop.assert_not_called()
                self.assertEqual(u.status()["state"],"ready")
