import unittest
from unittest.mock import patch
from rdc_update import select_release,UpdateChecker,BASE

def release(tag, suffix="windows-x64-setup.exe", prerelease=True):
    name="RDC-Tools-"+tag.lstrip("v")+"-"+suffix
    return {"tag_name":tag,"draft":False,"prerelease":prerelease,"assets":[{"name":n,"browser_download_url":BASE+"/download/"+tag+"/"+n} for n in (name,name+".sha256")]}

class UpdateTests(unittest.TestCase):
    def test_numeric_rc_and_stable(self):
        releases=[release("v2.0.0-rc.9"),release("v2.0.0-rc.16"),release("v2.0.0",prerelease=False)]
        self.assertEqual(select_release(releases,"2.0.0-rc.15","Windows","AMD64")["latest"],"2.0.0")
        self.assertEqual(select_release(releases[:2],"2.0.0-rc.15","Windows","AMD64")["latest"],"2.0.0-rc.16")
        self.assertEqual(select_release(releases[:2],"2.0.0-rc.16","Windows","AMD64")["state"],"current")
        self.assertEqual(select_release(releases[:2],"2.0.0","Windows","AMD64")["state"],"no_release")
    def test_platform_checksum_and_draft(self):
        r=release("v2.0.0-rc.16","macos-arm64.dmg")
        self.assertEqual(select_release([r],"2.0.0-rc.15","Darwin","arm64")["state"],"available")
        self.assertEqual(select_release([r],"2.0.0-rc.15","Darwin","x86_64")["state"],"no_release")
        r["assets"].pop()
        self.assertEqual(select_release([r],"2.0.0-rc.15","Darwin","arm64")["state"],"no_release")
    def test_failed_network_and_throttle(self):
        checker=UpdateChecker("2.0.0-rc.15")
        with patch("rdc_update.fetch_releases",side_effect=OSError("offline")) as fetch:
            self.assertEqual(checker.check()["state"],"error")
            self.assertEqual(checker.check(True)["state"],"error")
            self.assertEqual(fetch.call_count,1)
        self.assertEqual(checker.page(),BASE)
