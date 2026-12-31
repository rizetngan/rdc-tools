"""Isolated Chromium extension -> native host protocol acceptance (synthetic data)."""
import json, os, shlex, sys, tempfile, unittest
from pathlib import Path
from rdc_gpt_bridge import BridgeSession
from rdc_bridge_identity import HOST_NAME, EXTENSION_ID, ALLOWED_ORIGIN
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright=None
ROOT=Path(__file__).resolve().parents[1]
@unittest.skipUnless(sys.platform.startswith("linux") and sync_playwright and os.environ.get("RDC_NATIVE_BRIDGE_BROWSER")=="1","explicit Chromium fixture")
class NativeBridgeBrowserTest(unittest.TestCase):
    def test_extension_to_host_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            home=Path(d);profile=home/"profile";root=home/".rdc-tools"/"gpt-bridge"
            wrapper=home/"rdc-native-host"
            wrapper.write_text("#!/bin/sh\nexec "+shlex.quote(sys.executable)+" "+shlex.quote(str(ROOT/"rdc_gpt_bridge.py"))+' "$@"\n',encoding="utf-8")
            wrapper.chmod(0o700)
            manifest={"name":HOST_NAME,"description":"Synthetic test only","path":str(wrapper),"type":"stdio","allowed_origins":[ALLOWED_ORIGIN]}
            # Chromium resolves user NativeMessagingHosts relative to DIR_USER_DATA.
            # The explicit isolated --user-data-dir in this test overrides XDG_CONFIG_HOME.
            # https://chromium.googlesource.com/chromium/src/+/refs/heads/main/chrome/common/chrome_paths.cc
            folder=profile/"NativeMessagingHosts";folder.mkdir(parents=True)
            (folder/(HOST_NAME+".json")).write_text(json.dumps(manifest),encoding="utf-8")
            session=BridgeSession(root);session.open("browser-qa")
            ext=ROOT/"browser-import"
            env={**os.environ,"HOME":str(home),"XDG_CONFIG_HOME":str(home/".config")}
            with sync_playwright() as p:
                context=p.chromium.launch_persistent_context(str(profile),channel="chromium",headless=True,
                    env=env,args=[f"--disable-extensions-except={ext}",f"--load-extension={ext}"])
                try:
                    page=context.new_page()
                    page.goto(f"chrome-extension://{EXTENSION_ID}/popup.html")
                    probe=page.evaluate("(h)=>chrome.runtime.sendNativeMessage(h,{kind:'probe'})",HOST_NAME)
                    self.assertTrue(probe["ok"],probe)
                    result=page.evaluate("({host,nonce})=>chrome.runtime.sendNativeMessage(host,{kind:'submit',nonce,emails:['browser-fixture@example.test']})",{"host":HOST_NAME,"nonce":probe["nonce"]})
                    self.assertTrue(result["ok"],result)
                    preview=session.poll("browser-qa")
                    self.assertEqual(preview["text"],"RDC-CONNECTIONS-V1\nbrowser-fixture@example.test")
                    late=page.evaluate("(h)=>chrome.runtime.sendNativeMessage(h,{kind:'probe'})",HOST_NAME)
                    self.assertFalse(late["ok"])
                finally:
                    context.close();session.cancel()
