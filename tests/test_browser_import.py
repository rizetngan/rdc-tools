"""Render a synthetic, screenshot-based fixture, not a real authenticated GPT page."""
from pathlib import Path
import json
import unittest
import os
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

ROOT=Path(__file__).resolve().parents[1]
CAPTURE=(ROOT/"browser-import/capture.js").read_text(encoding="utf-8")
MANIFEST=json.loads((ROOT/"browser-import/manifest.json").read_text(encoding="utf-8"))

class ManifestTests(unittest.TestCase):
    def test_minimum_permissions(self):
        self.assertEqual(set(MANIFEST["permissions"]),{"activeTab","scripting","nativeMessaging","storage"})
        import base64,hashlib
        from rdc_bridge_identity import EXTENSION_ID
        key=base64.b64decode(MANIFEST["key"]); identity="".join(chr(97+int(c,16)) for c in hashlib.sha256(key).hexdigest()[:32]); self.assertEqual(identity,EXTENSION_ID)
        self.assertEqual(MANIFEST["content_scripts"][0]["matches"],["https://chatgpt.com/settings/plugins-settings*","https://chatgpt.com/settings/apps*","https://chatgpt.com/settings/plugins*","https://chatgpt.com/settings/account*"])
        self.assertFalse(MANIFEST["content_scripts"][0]["all_frames"])
        self.assertEqual(MANIFEST["background"]["service_worker"],"bridge-worker.js")
        for key in ("host_permissions","externally_connectable"):
            self.assertNotIn(key,MANIFEST)

@unittest.skipUnless(sync_playwright and os.environ.get("RDC_BROWSER_FIXTURE")=="1","browser fixture is explicit")
class BrowserCaptureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw=sync_playwright().start()
        cls.browser=cls.pw.chromium.launch(headless=True, **({'executable_path':os.environ['RDC_TEST_CHROMIUM']} if os.environ.get('RDC_TEST_CHROMIUM') else {}))
    @classmethod
    def tearDownClass(cls):
        cls.browser.close();cls.pw.stop()
    def check_fixture(self, content, hostname="chatgpt.com"):
        page=self.browser.new_page()
        url="https://"+hostname+"/settings/plugins/fixture"
        page.route(url,lambda route:route.fulfill(body=content,content_type="text/html; charset=utf-8"))
        try:
            page.goto(url)
            page.add_script_tag(content=CAPTURE)
            return page.evaluate("captureRdcVisibleAccounts()")
        finally:
            page.close()
    def test_scope_visible_rows_only(self):
        content="""<html><body><aside>private@example.test</aside><main>
        <h1>Remote Desktop Commander</h1><p>权限 before@example.test</p><section>
        <h2>已连接的账户</h2><div><span>A@example.test</span><span>个人</span></div>
        <div><span>b@example.test</span></div><div hidden>hidden@example.test</div>
        <span style='visibility:hidden'>invisible@example.test</span><div style='opacity:0'><span>opacity@example.test</span></div><div aria-hidden='true'>sr@example.test</div>
        <input value='secret@example.test'><div><button>连接另一个帐户</button></div></section>
        <p>about@example.test</p></main></body></html>"""
        self.assertEqual(self.check_fixture(content),{"ok":True,"emails":["a@example.test","b@example.test"]})
        self.assertFalse(self.check_fixture(content,"example.test")["ok"])
    def test_reject_wrong_plugin_missing_bounds_or_duplicates(self):
        for c in ("<aside><span>Remote Desktop Commander</span></aside><main><h1>Other plugin</h1><h2>Connected accounts</h2><p>wrong@example.test</p><button>Connect another account</button></main>", "<main><h1>Other plugin</h1><h2>Connected accounts</h2><p>a@example.test</p><button>Connect another account</button></main>",
                  "<main><h1>Remote Desktop Commander</h1><h2>Connected accounts</h2><p>a@example.test</p></main>",
                  "<main><h1>Remote Desktop Commander</h1><h2>Connected accounts</h2><h2>Connected accounts</h2><p>a@example.test</p><button>Connect another account</button></main>"):
            self.assertFalse(self.check_fixture(c)["ok"])

    def test_identity_scope_and_disambiguation(self):
        page=self.browser.new_page()
        try:
            url="https://chatgpt.com/settings/account"
            fixture="<main><h1>Account</h1><div><span>Email</span><span>gpt@example.test</span></div><div><span>Workspace</span><span>Personal</span></div><div hidden>not-visible@example.test</div></main>"
            page.route(url,lambda route:route.fulfill(body=fixture,content_type="text/html"))
            page.goto(url);page.add_script_tag(content=CAPTURE)
            self.assertEqual(page.evaluate("captureGptVisibleIdentity()"),{"ok":True,"email":"gpt@example.test","workspace":"Personal","workspace_visible":True})
            page.locator("main div").first.evaluate("(e)=>e.insertAdjacentHTML('beforeend','<span>other@example.test</span>')")
            self.assertFalse(page.evaluate("captureGptVisibleIdentity()")["ok"])
            page.locator("main").evaluate("(e)=>e.innerHTML='<h1>Account</h1><p>other@example.test</p><div><span>Email</span><input type=password value=secret@example.test></div>'")
            self.assertFalse(page.evaluate("captureGptVisibleIdentity()")["ok"])
        finally:page.close()
