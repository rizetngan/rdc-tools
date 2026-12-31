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
                    # Real injected content-script path, not popup or direct native call.
                    from rdc_gpt_bridge import GPT_URL, GPT_LIST_URL
                    from urllib.parse import urlsplit
                    session.open("page-qa")
                    direct=session.url("page-qa","detail")
                    fallback=session.url("page-qa","list")
                    other_path="/settings/plugins-settings/plugin_other"
                    brand='<main><h1>Remote Desktop Commander</h1><section><h2>已连接的账户</h2><div>first@example.test</div><div>second@example.test</div><button>连接另一个账户</button></section></main>'
                    listing='<main><a href="'+other_path+'"><span>Other plugin</span></a><a href="'+urlsplit(GPT_URL).path+'"><span>Remote Desktop Commander</span><p>Use your computer from chat</p></a></main>'
                    page_state={"login":False,"second":False}
                    brand2='<main><h1>Remote Desktop Commander</h1><section><h2>Connected accounts</h2><div>another-gpt@example.test</div><button>Connect another account</button></section></main>'
                    def route_page(route):
                        path=urlsplit(route.request.url).path
                        if page_state["login"] and path==urlsplit(GPT_URL).path:
                            return route.fulfill(body="<html><script>location.replace(\'https://chatgpt.com/auth/login\')</script><body>Redirecting to login</body></html>",content_type="text/html; charset=utf-8")
                        html=((brand2 if page_state["second"] else brand) if path==urlsplit(GPT_URL).path else listing if path==urlsplit(GPT_LIST_URL).path else '<main><h1>Other plugin</h1><section><h2>Connected accounts</h2><p>wrong@example.test</p><button>Connect another account</button></section></main>')
                        route.fulfill(body=html,content_type="text/html; charset=utf-8")
                    context.route("https://chatgpt.com/**",route_page)
                    tab=context.new_page()
                    page_state["login"]=True
                    tab.goto(direct)
                    tab.wait_for_url(lambda url:urlsplit(url).path=="/auth/login",timeout=10000)
                    self.assertEqual(tab.locator("#rdc-tools-import-panel").count(),0)
                    self.assertFalse(session.poll("page-qa")["helper_seen"])
                    page_state["login"]=False
                    tab.goto(GPT_URL)
                    self.assertEqual(tab.locator("#rdc-tools-import-panel").count(),0)
                    self.assertFalse(session.poll("page-qa")["helper_seen"])
                    tab.goto(GPT_URL+"#rdc-tools-import="+"x"*24)
                    tab.locator("#rdc-tools-import-panel").wait_for()
                    tab.get_by_text("未检测到本机有效导入",exact=False).wait_for()
                    self.assertFalse(session.poll("page-qa")["helper_seen"])
                    tab.goto(direct)
                    panel=tab.locator("#rdc-tools-import-panel")
                    panel.wait_for()\n                    tab.wait_for_function("document.querySelector(\'#rdc-tools-import-panel\')?.shadowRoot?.textContent.includes(\'请先确认浏览器\') || document.querySelector(\'#rdc-tools-import-panel\')?.shadowRoot?.textContent.includes(\'未检测到\')",timeout=7000)\n                    print("MARKED DETAIL:", urlsplit(tab.url).path, panel.evaluate("(e)=>e.shadowRoot.textContent"), "helper_seen=",session.poll("page-qa")["helper_seen"],flush=True)\n                    self.assertTrue(panel.get_by_role("button",name="读取当前 GPT 的 RDC 账号").is_enabled())\n                    panel.get_by_role("button",name="读取当前 GPT 的 RDC 账号").click()
                    panel.get_by_text("已识别 2 个邮箱",exact=False).wait_for()
                    tab.locator("main section div").first.evaluate("(e)=>e.textContent='changed@example.test'")
                    panel.get_by_role("button",name="确认并回到 RDC Tools").click()
                    panel.get_by_text("页面账号列表已变化",exact=False).wait_for()
                    self.assertTrue(session.poll("page-qa")["pending"])
                    self.assertTrue(session.poll("page-qa")["helper_seen"])
                    session.cancel("page-qa")
                    session.open("fallback-qa")
                    fallback=session.url("fallback-qa","list")
                    tab.goto(fallback)
                    panel=tab.locator("#rdc-tools-import-panel")
                    panel.get_by_role("button",name="定位 RDC 详情页").wait_for()
                    panel.get_by_role("button",name="定位 RDC 详情页").click()
                    tab.wait_for_url(lambda url:urlsplit(url).path==urlsplit(GPT_URL).path and urlsplit(url).fragment=="rdc-tools-import="+session.flow,timeout=10000)
                    panel=tab.locator("#rdc-tools-import-panel")
                    panel.get_by_role("button",name="读取当前 GPT 的 RDC 账号").wait_for()
                    panel.get_by_role("button",name="读取当前 GPT 的 RDC 账号").click()
                    panel.get_by_text("已识别 2 个邮箱",exact=False).wait_for()
                    self.assertTrue(session.poll("fallback-qa")["pending"])
                    panel.get_by_role("button",name="确认并回到 RDC Tools").click()
                    panel.get_by_text("已回传 2 个 RDC 账号",exact=False).wait_for()
                    self.assertEqual(session.poll("fallback-qa")["text"],"RDC-CONNECTIONS-V1\nfirst@example.test\nsecond@example.test")
                    # A new request must not expose the previous page or wrong plugin.
                    session.open("different-qa")
                    tab.goto("https://chatgpt.com"+other_path+"#rdc-tools-import="+session.flow)
                    panel=tab.locator("#rdc-tools-import-panel")
                    panel.get_by_role("button",name="定位 RDC 详情页").click()
                    panel.get_by_text("暂未找到唯一可用 RDC 设置链接",exact=False).wait_for()
                    self.assertTrue(session.poll("different-qa")["pending"])
                    self.assertEqual(panel.get_by_text("wrong@example.test").count(),0)
                    # A different authenticated account fixture carries a completely separate list.
                    session.cancel("different-qa")
                    session.open("new-gpt-qa")
                    page_state["second"]=True
                    tab.goto(session.url("new-gpt-qa","detail"))
                    panel=tab.locator("#rdc-tools-import-panel")
                    panel.get_by_role("button",name="读取当前 GPT 的 RDC 账号").click()
                    panel.get_by_text("已识别 1 个邮箱",exact=False).wait_for()
                    self.assertTrue(panel.get_by_text("another-gpt@example.test",exact=True).is_visible())
                    self.assertEqual(panel.get_by_text("first@example.test",exact=True).count(),0)
                    panel.get_by_role("button",name="确认并回到 RDC Tools").click()
                    panel.get_by_text("已回传 1 个 RDC 账号",exact=False).wait_for()
                    self.assertEqual(session.poll("new-gpt-qa")["text"],"RDC-CONNECTIONS-V1\nanother-gpt@example.test")

                finally:
                    context.close();session.cancel()
