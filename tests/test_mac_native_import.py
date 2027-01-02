"""Synthetic protocol, parser and platform tests. No real accounts or sites."""
import sys
import threading
import time
import unittest
from unittest.mock import patch

import rdc_mac_native as m
import rdc_combined_import as combined

FLOW="abcdefghijklmnopqrstuvwx"
ID=m.Label
ACCOUNT=[ID("Account"),ID("Email"),ID("The email address linked to your account"),ID("gpt@example.test"),ID("Plan"),ID("Plus")]
DETAIL=[ID("Remote Desktop Commander"),ID("Connected accounts"),ID("one@example.test"),ID("Primary"),ID("two@example.test"),ID("Connect another account")]

class FakeClock:
    def __init__(self): self.t=0
    def now(self): return self.t
    def sleep(self, seconds): self.t+=seconds

class FakeDriver:
    def __init__(self, *, after=None, detail=None, changed_tab=False, fail_nav=False, cancel=None):
        self.page=m.ACCOUNT_PATH
        self.account=ACCOUNT
        self.after=ACCOUNT if after is None else after
        self.detail=DETAIL if detail is None else detail
        self.identity=object()
        self.phase=0
        self.changed_tab=changed_tab
        self.fail_nav=fail_nav
        self.cancel=cancel
        self.calls=[]
    def target(self,path,flow,identity=None):
        self.calls.append(("target",path))
        if flow!=FLOW or self.page!=path or identity is not None and identity is not self.identity or self.changed_tab and self.phase==1:
            return None
        return self.identity
    def labels(self,target,path,flow):
        self.calls.append(("labels",path))
        if self.cancel is not None:
            self.cancel.set()
        if self.target(path,flow,target) is None: return None
        return self.detail if path==m.DETAIL_PATH else self.account if self.phase==0 else self.after
    def navigate(self,target,src,dst,flow):
        self.calls.append(("navigate",src,dst))
        if self.fail_nav or self.target(src,flow,target) is None: return False
        self.page=dst
        self.phase+=1
        return True

class NativeMacTests(unittest.TestCase):
    def run_fake(self,driver, cancel=None):
        clock=FakeClock()
        return m.run_flow(driver,FLOW,cancel or threading.Event(),100,"chrome",now=clock.now,sleep=clock.sleep)
    def test_urls_are_exact(self):
        url=m.marker_url(m.ACCOUNT_PATH,FLOW)
        self.assertTrue(m.expected_url(url,m.ACCOUNT_PATH,FLOW))
        self.assertTrue(m.expected_url(url.removeprefix("https://"),m.ACCOUNT_PATH,FLOW))
        for suspect in (url.replace("https:","http:"),url.replace("chatgpt.com","chatgpt.com.evil.test"),url.replace("chatgpt.com","me@chatgpt.com"),url.replace("chatgpt.com","chatgpt.com:444"),url.replace(FLOW,"x"*24),url.replace(m.ACCOUNT_PATH,m.DETAIL_PATH),url.replace("#","?q=1#")):
            self.assertFalse(m.expected_url(suspect,m.ACCOUNT_PATH,FLOW))
    def test_account_requires_explicit_unique_row(self):
        self.assertEqual(m.parse_identity(ACCOUNT),dict(email="gpt@example.test",workspace="",workspace_visible=False))
        self.assertIsNone(m.parse_identity([ID("Account"),ID("gpt@example.test")]))
        self.assertIsNone(m.parse_identity(ACCOUNT+[ID("Email"),ID("other@example.test")]))
        self.assertIsNone(m.parse_identity([ID("Account"),ID("Email"),ID("unrelated"),ID("gpt@example.test")]))
        self.assertIsNone(m.parse_identity([ID("Account"),ID("Email"),ID("gpt@example.test",False)]))
    def test_workspace_only_when_explicit(self):
        self.assertEqual(m.parse_identity(ACCOUNT+[ID("Current workspace"),ID("Personal")])["workspace"],"Personal")
        self.assertIsNone(m.parse_identity(ACCOUNT+[ID("Current workspace"),ID("other@example.test")]))
    def test_list_requires_title_and_both_boundaries(self):
        self.assertEqual(m.parse_accounts([ID("unrelated@example.test")]+DETAIL+[ID("outside@example.test")]),["one@example.test","two@example.test"])
        for items in (DETAIL[1:],DETAIL[:-1],DETAIL+[ID("Connected accounts"),ID("other@example.test"),ID("Connect another account")],[ID("Remote Desktop Commander"),ID("Connected accounts"),ID("Connect another account")]):
            self.assertIsNone(m.parse_accounts(items))
    def test_aggregate_not_guessed_or_partial(self):
        a=DETAIL[:2]+[ID("one@example.testPrimary",False),ID("one@example.test")]+DETAIL[4:]
        self.assertEqual(m.parse_accounts(a),["one@example.test","two@example.test"])
        self.assertIsNone(m.parse_accounts(DETAIL[:2]+[ID("one@example.testPrimary",False),ID("two@example.test")]+DETAIL[-1:]))
        self.assertIsNone(m.parse_accounts(DETAIL[:2]+[ID("one@example.testPrimary")]+DETAIL[-1:]))
    def test_end_to_end_same_tab(self):
        driver=FakeDriver()
        result=self.run_fake(driver)
        self.assertTrue(result["ok"],result)
        self.assertEqual(result["emails"],["one@example.test","two@example.test"])
        self.assertEqual(result["identity"]["email"],"gpt@example.test")
        self.assertFalse(result["identity_only"])
        self.assertEqual([x for x in driver.calls if x[0]=="navigate"],[("navigate",m.ACCOUNT_PATH,m.DETAIL_PATH),("navigate",m.DETAIL_PATH,m.ACCOUNT_PATH)])
        self.assertGreaterEqual(driver.calls.count(("labels",m.ACCOUNT_PATH)),4)
        self.assertGreaterEqual(driver.calls.count(("labels",m.DETAIL_PATH)),2)
    def test_changed_identity_or_tab_fails(self):
        changed=[ID("Account"),ID("Email"),ID("different@example.test")]
        self.assertEqual(self.run_fake(FakeDriver(after=changed))["code"],"changed")
        self.assertEqual(self.run_fake(FakeDriver(changed_tab=True))["code"],"detail-tab")
    def test_missing_list_identity_only_after_recheck(self):
        r=self.run_fake(FakeDriver(detail=DETAIL[:-1]))
        self.assertTrue(r["ok"]); self.assertTrue(r["identity_only"]);self.assertEqual(r["emails"],[])
    def test_cancel_never_navigates(self):
        cancel=threading.Event()
        driver=FakeDriver(cancel=cancel)
        self.assertEqual(self.run_fake(driver,cancel)["code"],"cancelled")
        self.assertFalse(any(item[0]=="navigate" for item in driver.calls))
    def test_navigation_failure_is_bounded(self):
        self.assertEqual(self.run_fake(FakeDriver(fail_nav=True))["code"],"navigation")
    def test_combined_routes_mac_to_native(self):
        with patch.object(combined.sys,"platform","darwin"),patch.object(m,"read",return_value=self.run_fake(FakeDriver())) as reader:
            r=combined._read(FLOW,threading.Event(),time.monotonic()+60,"chrome")
        self.assertTrue(r["ok"]);self.assertEqual(r["count"],2);reader.assert_called_once()
    def test_permission_denial_prevents_start(self):
        session=combined.CombinedImportSession()
        with patch.object(combined.sys,"platform","darwin"),patch.object(combined,"flow_supported",return_value=True),patch.object(m,"permission",return_value=False):
            with self.assertRaisesRegex(ValueError,"辅助功能"):
                session.open("fixture",browser="chrome")
        self.assertIsNone(session.thread)
    @unittest.skipUnless(sys.platform=="darwin","macOS native framework smoke")
    def test_real_framework_available_without_prompt(self):
        self.assertTrue(m.supported())
        import ApplicationServices as ax
        self.assertIsNotNone(ax.AXUIElementCreateSystemWide())
        self.assertIsInstance(m.permission(),bool)

if __name__=="__main__":unittest.main()
