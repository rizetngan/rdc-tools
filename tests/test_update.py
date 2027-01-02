import unittest
import threading
import time
from unittest.mock import patch
from rdc_update import select_release,UpdateChecker,BASE,RELEASES,fetch_releases,MetadataRedirect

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

    def test_stable_uses_small_latest_metadata_and_supported_asset(self):
        stable=release("v2.0.4","macos-arm64.dmg",prerelease=False)
        with patch("rdc_update.network_opener"),patch("rdc_update._read_json",return_value=stable) as read:
            self.assertEqual(fetch_releases("2.0.2","Darwin","arm64"),[stable])
            self.assertEqual(read.call_count,1)
            self.assertEqual(read.call_args.args[1],RELEASES+"/latest")

    def test_latest_without_compatible_assets_falls_back_to_bounded_page(self):
        other=release("v2.0.4",prerelease=False)
        mac=release("v2.0.3","macos-arm64.dmg",prerelease=False)
        with patch("rdc_update.network_opener"),patch("rdc_update._read_json",side_effect=[other,[other,mac]]) as read:
            self.assertEqual(fetch_releases("2.0.2","Darwin","arm64"),[other,mac])
            self.assertEqual(read.call_args.args[1],RELEASES+"?per_page=10&page=1")
        with self.assertRaises(ValueError):
            MetadataRedirect().redirect_request(None,None,302,"",{},"https://other.example/evil")

    def test_rc_keeps_candidate_channel(self):
        rc=release("v2.0.4-rc.4")
        with patch("rdc_update.network_opener"),patch("rdc_update._read_json",return_value=[rc]) as read:
            self.assertEqual(fetch_releases("2.0.4-rc.3","Windows","AMD64"),[rc])
            self.assertIn("per_page=10",read.call_args.args[1])

    def test_overall_timeout_does_not_block_page_or_retry_and_late_result_ignored(self):
        start=threading.Event();release_worker=threading.Event();old=release("v2.0.5",prerelease=False)
        fresh=release("v2.0.4",prerelease=False)
        def fetch(*args,**kwargs):
            if not start.is_set():
                start.set()
                release_worker.wait(2)
                return [old]
            return [fresh]
        checker=UpdateChecker("2.0.3",timeout=.12)
        try:
            with patch("rdc_update.platform.system",return_value="Windows"),patch("rdc_update.platform.machine",return_value="AMD64"),patch("rdc_update.fetch_releases",side_effect=fetch):
                begin=time.monotonic()
                self.assertEqual(checker.check()["error_kind"],"timeout")
                self.assertLess(time.monotonic()-begin,1)
                self.assertEqual(checker.page(),BASE)
                with checker._lock: checker._last-=4
                self.assertEqual(checker.check(True)["latest"],"2.0.4")
                release_worker.set()
                end=time.monotonic()+1
                while checker._workers and time.monotonic()<end:time.sleep(.01)
                self.assertEqual(checker.check()["latest"],"2.0.4")
        finally:
            release_worker.set()

    def test_changed_proxy_invalidates_cache(self):
        proxy=[None]
        checker=UpdateChecker("2.0.3",proxy_getter=lambda:proxy[0])
        with patch("rdc_update.platform.system",return_value="Windows"),patch("rdc_update.platform.machine",return_value="AMD64"),patch("rdc_update.fetch_releases",return_value=[release("v2.0.4",prerelease=False)]) as fetch:
            self.assertEqual(checker.check()["state"],"available")
            proxy[0]="http://127.0.0.1:10808"
            self.assertEqual(checker.check()["state"],"available")
            self.assertEqual(fetch.call_count,2)
            self.assertEqual(fetch.call_args.args[3],proxy[0])
