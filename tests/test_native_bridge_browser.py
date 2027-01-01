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
            folder=profile/"NativeMessagingHosts";folder.mkdir(parents=True)
            (folder/(HOST_NAME+".json")).write_text(json.dumps(manifest),encoding="utf-8")
            session=BridgeSession(root);session.open("browser-qa")
            ext=ROOT/"browser-import"
            env={**os.environ,"HOME":str(home),"XDG_CONFIG_HOME":str(home/".config")}
            with sync_playwright() as p:
                context=p.chromium.launch_persistent_context(str(profile),channel="chromium",headless=True,**({"executable_path":os.environ["RDC_TEST_CHROMIUM"]} if os.environ.get("RDC_TEST_CHROMIUM") else {}),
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
                    # Automatic marked account -> list -> account verification. All data is synthetic.
                    from rdc_gpt_bridge import GPT_URL, GPT_ACCOUNT_URL
                    from urllib.parse import urlsplit
                    page_state={"second":False,"switch_on_detail":False,"missing":False}
                    def route_page(route):
                        path=urlsplit(route.request.url).path
                        if path==urlsplit(GPT_ACCOUNT_URL).path:
                            email="gpt-b@example.test" if page_state["second"] else "gpt-a@example.test"
                            html=f"<main><h1>Account</h1><div><span>Email</span><span>{email}</span></div><div><span>Workspace</span><span>Personal</span></div></main>"
                        elif path==urlsplit(GPT_URL).path:
                            if page_state["switch_on_detail"]:page_state["second"]=True
                            html='<main><h1>Remote Desktop Commander</h1><section><h2>Connected accounts</h2><div>rdc-one@example.test</div><div>rdc-two@example.test</div><button>Connect another account</button></section></main>' if not page_state["missing"] else '<main><h1>Remote Desktop Commander</h1><button>Connect</button></main>'
                        else:html="<main><h1>Other plugin</h1></main>"
                        route.fulfill(body=html,content_type="text/html; charset=utf-8")
                    context.route("https://chatgpt.com/**",route_page)
                    tab=context.new_page();tab.bring_to_front()
                    session.open("different-qa");page_state["switch_on_detail"]=True
                    tab.goto(session.url("different-qa","identity"))
                    panel=tab.locator("#rdc-tools-import-panel")
                    panel.get_by_text("当前 GPT 登录身份或工作区已变化",exact=False).wait_for(timeout=20000)
                    self.assertTrue(session.poll("different-qa")["pending"])
                    session.cancel("different-qa")
                    session.open("second-qa");page_state["switch_on_detail"]=False
                    tab.goto(session.url("second-qa","identity"))
                    panel.get_by_text("已回传 GPT 身份和 2 个 RDC 关联",exact=False).wait_for(timeout=20000)
                    result=session.poll("second-qa")
                    self.assertEqual(result["identity"],{"email":"gpt-b@example.test","workspace":"Personal","workspace_visible":True})
                    self.assertEqual(result["text"],"RDC-CONNECTIONS-V1\nrdc-one@example.test\nrdc-two@example.test")
                    session.open("identity-only-qa");page_state["missing"]=True
                    tab.goto(session.url("identity-only-qa","identity"))
                    panel.get_by_role("button",name="仅保存 GPT 身份").click(timeout=25000)
                    panel.get_by_text("已回传 GPT 身份；RDC 关联尚未读取",exact=False).wait_for(timeout=20000)
                    result=session.poll("identity-only-qa")
                    self.assertTrue(result["identity_only"]);self.assertEqual(result["count"],0)
                    self.assertEqual(result["identity"]["email"],"gpt-b@example.test")

                finally:
                    context.close();session.cancel()
