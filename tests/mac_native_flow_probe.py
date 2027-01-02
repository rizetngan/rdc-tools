"""Real Chrome/Edge macOS AX synthetic fixture; requires ordinary OS AX consent.

No site, existing browser data, credentials, or TCC database is touched.
Run in a disposable desktop with Accessibility already allowed for this test
process, or with --require-permission to fail rather than skip.
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import rdc_mac_native as m

FLOW="abcdefghijklmnopqrstuvwx"
ACCOUNT="<main><h1>Account</h1><section><h2>Email</h2><p>The email address linked to your account</p><p>gpt@example.test</p></section><section><h2>Current workspace</h2><p>Personal</p></section></main>"
DETAIL="<main><h1>Remote Desktop Commander</h1><h2>Connected accounts</h2><ul><li>one@example.test</li><li>two@example.test</li></ul><button>Connect another account</button></main>"

VISITS=[]
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path=urlsplit(self.path).path
        VISITS.append(path)
        page=ACCOUNT if path==m.ACCOUNT_PATH else DETAIL if path==m.DETAIL_PATH else None
        if page is None: self.send_error(404);return
        body=("<!doctype html><html lang=en><title>RDC native synthetic fixture</title><body>"+page+"</body></html>").encode()
        self.send_response(200);self.send_header("Content-Type","text/html; charset=utf-8");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
    def log_message(self,*args):pass

def diagnose(driver,proc):
    # Only the dedicated synthetic browser process, never other windows.
    front=driver.appkit.NSWorkspace.sharedWorkspace().frontmostApplication()
    print("FIXTURE DIAG",{"pid":proc.pid,"alive":proc.poll() is None,"front_pid":int(front.processIdentifier()) if front else None,"front_bundle":str(front.bundleIdentifier()) if front else None,"visits":VISITS},flush=True)
    app=driver.ax.AXUIElementCreateApplication(proc.pid)
    w=driver.get(app,"AXFocusedWindow")
    windows=driver.get(app,"AXWindows") or []
    print("FIXTURE AX windows",len(windows),"focused",w is not None,"enhanced",driver.get(app,"AXEnhancedUserInterface"),flush=True)
    if w is None:return
    stack=[(w,0)]
    seen=0
    while stack and seen<160:
        q,depth=stack.pop();seen+=1
        role=driver.string(q,"AXRole")
        if role=="AXWebArea":
            print("AX",depth,role,"url",driver.string(q,"AXURL"),flush=True)
            continue
        if role in {"AXTextField","AXTextArea","AXTabGroup","AXRadioButton","AXTab","AXToolbar","AXWindow","AXButton","AXGroup"}:
            print("AX",depth,role,{"title":driver.string(q,"AXTitle"),"desc":driver.string(q,"AXDescription"),"id":driver.string(q,"AXIdentifier"),"sub":driver.string(q,"AXSubrole"),"rd":driver.string(q,"AXRoleDescription"),"selected":driver.get(q,"AXSelected"),"value":str(driver.get(q,"AXValue"))[:250],"selected_count":len(driver.get(q,"AXSelectedChildren") or [])},flush=True)
        stack.extend((c,depth+1) for c in reversed(driver.children(q)))

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--require-permission",action="store_true");ap.add_argument("--browser",choices=("chrome","msedge"));args=ap.parse_args()
    if sys.platform!="darwin":print("SKIP: macOS only");return 0
    if not m.supported():raise RuntimeError("Native AX framework unavailable")
    if not m.permission():
        if args.require_permission:raise RuntimeError("Grant Accessibility normally before the native fixture")
        print("SKIP: macOS Accessibility permission not granted; no live-browser claim");return 0
    server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    origin=f"http://127.0.0.1:{server.server_port}"
    def marker(path,flow):return origin+path+"#rdc-tools-import="+flow
    def expected(v,path,flow):
        if isinstance(v,str) and v.startswith("127.0.0.1:"):v="http://"+v
        return v==marker(path,flow)
    count=0
    try:
        for browser,app in m.installed().items():
            if args.browser and browser!=args.browser:continue
            exe=app/"Contents"/"MacOS"/("Google Chrome" if browser=="chrome" else "Microsoft Edge")
            if not exe.is_file():continue
            with tempfile.TemporaryDirectory(prefix="rdc-native-fixture-",ignore_cleanup_errors=True) as prof:
                proc=subprocess.Popen([str(exe),"--user-data-dir="+prof,"--no-first-run","--no-default-browser-check","--disable-background-networking","--disable-sync","--use-mock-keychain","--new-window",marker(m.ACCOUNT_PATH,FLOW)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                driver=None
                try:
                    with patch.object(m,"expected_url",expected),patch.object(m,"marker_url",marker):
                        deadline=time.monotonic()+100
                        driver=m.AXDriver(browser,threading.Event(),deadline)
                        # Activate ONLY the isolated process. When switching from
                        # Chrome to Edge, macOS 15 can keep Chrome foreground even
                        # after activateWithOptions_ returns. With ordinary AX
                        # consent, explicitly raise the exact synthetic window.
                        activated=False
                        for _ in range(90):
                            app=driver.appkit.NSRunningApplication.runningApplicationWithProcessIdentifier_(proc.pid)
                            if app is not None and str(app.bundleIdentifier())==m.BUNDLE_IDS[browser] and app.isFinishedLaunching():
                                axapp=driver.ax.AXUIElementCreateApplication(proc.pid)
                                window=driver.get(axapp,"AXFocusedWindow")
                                if window is not None:
                                    app.activateWithOptions_(driver.appkit.NSApplicationActivateIgnoringOtherApps)
                                    driver.ax.AXUIElementSetAttributeValue(axapp,"AXFrontmost",True)
                                    driver.ax.AXUIElementPerformAction(window,"AXRaise")
                                    time.sleep(.3)
                                    if driver.front()==proc.pid:
                                        activated=True
                                        break
                            time.sleep(.3)
                        if not activated:diagnose(driver,proc);raise RuntimeError("Isolated synthetic browser did not become foreground: "+browser)
                        real_front=driver.front
                        def fixture_front():
                            pid=real_front()
                            return pid if pid==proc.pid else None
                        driver.front=fixture_front
                        result=m.run_flow(driver,FLOW,threading.Event(),deadline,browser)
                        if not result.get("ok"):diagnose(driver,proc)
                        assert result.get("ok") and result.get("identity")==dict(email="gpt@example.test",workspace="Personal",workspace_visible=True) and result.get("emails")==["one@example.test","two@example.test"], result
                        print("PASS: real macOS AX browser synthetic fixture",browser,flush=True);count+=1
                finally:
                    if driver:driver.close()
                    if proc.poll() is None:
                        proc.terminate()
                        try:proc.wait(timeout=10)
                        except subprocess.TimeoutExpired:proc.kill();proc.wait()
        if not count:
            if args.require_permission or args.browser:raise RuntimeError("Requested supported browser not found")
            print("SKIP: no supported browser installed")
        return 0
    finally:server.shutdown();server.server_close()

if __name__=="__main__":raise SystemExit(main())
