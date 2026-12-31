"""Native foreground UIA integration test on a dedicated Windows CI desktop.

A separately compiled fixture-only reader permits localhost. The release
reader never includes this exception. No production site, accounts, sessions
or browser profiles are used.
"""
import ctypes
import ctypes.wintypes as wt
import http.server
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import threading
import time

ROOT=Path(__file__).resolve().parents[1]
PATH="/settings/plugins-settings/plugin_asdk_app_6a057d268ebc81919918d37eec718425"
TITLE="RDC UIA fixture"
EXPECTED=["one@example.test","two@example.test"]+[f"user{i}@example.test" for i in range(3,10)]
ROWS="".join(f'<div role="listitem"><span>{email}</span><span>{"Primary" if i==0 else "Personal" if i%3==0 else ""}</span></div>'
             for i,email in enumerate(EXPECTED))
HTML=f"""<!doctype html><meta charset=utf-8><title>{TITLE}</title><style>span{{display:block}}</style>
<nav>other@example.test</nav><main><div>Remote Desktop Commander</div><h1>Remote Desktop Commander</h1>
<h2>Connected accounts</h2><div role=list>{ROWS}</div>
<button>Connect another account</button><p>ignore@example.test</p></main>"""
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != PATH:
            self.send_error(404); return
        body=HTML.encode()
        self.send_response(200);self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
    def log_message(self,*args): pass

def browser_path(name):
    pf=Path(os.environ["ProgramFiles"]); x86=Path(os.environ.get("ProgramFiles(x86)",str(pf)))
    suffix={"chrome":"Google/Chrome/Application/chrome.exe","msedge":"Microsoft/Edge/Application/msedge.exe",
            "firefox":"Mozilla Firefox/firefox.exe"}[name]
    for base in (pf,x86):
        p=base/suffix
        if p.is_file(): return p
    raise RuntimeError(name+" not installed on CI desktop")

def compile_fixture(folder):
    windir=Path(os.environ["WINDIR"]);csc=windir/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    refs=[]
    for name in ("UIAutomationClient","UIAutomationTypes","WindowsBase"):
        refs.append("/reference:"+str(next((windir/"Microsoft.NET/assembly/GAC_MSIL"/name).rglob(name+".dll"))))
    exe=folder/"ReadRdc.exe"
    subprocess.run([str(csc),"/nologo","/target:exe","/platform:anycpu","/define:UIA_FIXTURE","/codepage:65001",
                    "/out:"+str(exe),*refs,str(ROOT/"native-import/ReadRdc.cs")],check=True)
    overlay=folder/"ReaderOverlay.exe"
    subprocess.run([str(csc),"/nologo","/target:exe","/platform:anycpu","/codepage:65001",
                    "/out:"+str(overlay),str(ROOT/"native-import/ReaderOverlay.cs")],check=True)
    return exe, overlay

def overlay_click(overlay,flow,expected_hwnd):
    # Real mouse click on the dedicated overlay on the isolated CI desktop.
    # The browser must retain foreground identity after the click.
    u=ctypes.WinDLL("user32",use_last_error=True)
    u.GetForegroundWindow.restype=wt.HWND
    u.GetWindowRect.argtypes=[wt.HWND,ctypes.POINTER(wt.RECT)]
    u.FindWindowW.argtypes=[wt.LPCWSTR,wt.LPCWSTR];u.FindWindowW.restype=wt.HWND
    u.FindWindowExW.argtypes=[wt.HWND,wt.HWND,wt.LPCWSTR,wt.LPCWSTR];u.FindWindowExW.restype=wt.HWND
    p=subprocess.Popen([str(overlay),flow],stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        end=time.monotonic()+15
        while time.monotonic()<end:
            hwnd=u.FindWindowW(None,"RDC Tools · 读取连接")
            if hwnd:
                button=u.FindWindowExW(hwnd,None,None,"读取当前 RDC 页面")
                if button:
                    rect=wt.RECT();assert u.GetWindowRect(button,ctypes.byref(rect))
                    assert u.GetForegroundWindow()==expected_hwnd,"overlay activated before click"
                    u.SetCursorPos((rect.left+rect.right)//2,(rect.top+rect.bottom)//2)
                    u.mouse_event(2,0,0,0,0);u.mouse_event(4,0,0,0,0)
                    time.sleep(.15)
                    assert u.GetForegroundWindow()==expected_hwnd,"overlay stole foreground"
                    raw,_=p.communicate(timeout=20)
                    result=json.loads(raw.decode("utf-8-sig"))
                    assert result.get("ok") and result.get("emails")==EXPECTED,result
                    return
            time.sleep(.2)
        raise RuntimeError("overlay button not visible")
    finally:
        if p.poll() is None:p.kill();p.communicate()

def foreground_fixture(name, timeout=30):
    # Find the dedicated synthetic test window, not any other browser window.
    u=ctypes.WinDLL("user32",use_last_error=True)
    u.GetForegroundWindow.restype=wt.HWND
    u.GetWindowTextW.argtypes=[wt.HWND,wt.LPWSTR,ctypes.c_int]
    u.IsWindowVisible.argtypes=[wt.HWND]
    u.SetForegroundWindow.argtypes=[wt.HWND]
    u.ShowWindow.argtypes=[wt.HWND,ctypes.c_int]
    callback=ctypes.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        matches=[]
        @callback
        def visit(hwnd,_):
            if u.IsWindowVisible(hwnd):
                buf=ctypes.create_unicode_buffer(512);u.GetWindowTextW(hwnd,buf,len(buf))
                if TITLE in buf.value: matches.append(hwnd)
            return True
        u.EnumWindows(visit,0)
        if len(matches)==1:
            u.ShowWindow(matches[0],9);u.SetForegroundWindow(matches[0])
            if u.GetForegroundWindow()==matches[0]: return matches[0]
        time.sleep(.4)
    raise RuntimeError(name+" fixture UI not in foreground; interactive desktop required")

def main():
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    results={}
    with tempfile.TemporaryDirectory(prefix="rdc-uia-ci-",ignore_cleanup_errors=True) as path:
        folder=Path(path);exe,overlay=compile_fixture(folder)
        for name in ("chrome","msedge","firefox"):
            flow=secrets.token_urlsafe(18);profile=folder/name;profile.mkdir()
            url=f"http://127.0.0.1:{server.server_port}{PATH}#rdc-tools-import={flow}"
            proc=None
            try:
                path=browser_path(name)
                if name=="firefox":
                    # Test-only fresh profile: disable first-run welcome page
                    # and default-browser prompt. No user profile or consent
                    # setting is changed; actual legal/onboarding dialogs fail closed.
                    (profile/"user.js").write_text(
                        'user_pref("browser.aboutwelcome.enabled", false);\n'
                        'user_pref("browser.shell.checkDefaultBrowser", false);\n'
                        'user_pref("browser.startup.homepage_override.mstone", "ignore");\n',
                        encoding="utf-8")
                    args=[str(path),"-no-remote","-profile",str(profile),"-new-window",url]
                else:
                    args=[str(path),"--user-data-dir="+str(profile),"--no-first-run","--no-default-browser-check","--new-window",url]
                proc=subprocess.Popen(args)
                hwnd=foreground_fixture(name)
                time.sleep(1.5)
                if name=="firefox":
                    # On the isolated CI desktop only, dismiss (never accept)
                    # Firefox's first-run spotlight using its normal Escape
                    # action. If the welcome remains blocking, fail closed.
                    desktop=ctypes.WinDLL("user32",use_last_error=True)
                    desktop.GetForegroundWindow.restype=wt.HWND
                    if desktop.GetForegroundWindow()==hwnd:
                        desktop.keybd_event(0x1b,0,0,0)
                        desktop.keybd_event(0x1b,0,2,0)
                    time.sleep(1.5)
                out=None
                for attempt in range(3):
                    r=subprocess.run([str(exe),flow],capture_output=True,timeout=20,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
                    out=json.loads(r.stdout.decode("utf-8-sig"))
                    if out.get("ok"): break
                    print(name+" fixture diagnostics: "+r.stderr.decode("utf-8",errors="replace")[-12000:])
                    time.sleep(1.2)
                if not (out and out.get("ok") and out.get("browser")==name and out.get("emails")==EXPECTED):
                    print(name+" fixture diagnostics: "+r.stderr.decode("utf-8",errors="replace")[-12000:])
                    raise AssertionError(out)
                overlay_click(overlay,flow,hwnd)
                results[name]="PASS: exact marked fixture, bounded list, non-activating overlay click"
            except Exception as e:
                results[name]="FAIL: "+str(e)
            finally:
                # CI-only dedicated profile; stop only the process started for this fixture.
                if proc is not None:
                    subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],capture_output=True)
                time.sleep(.5)
        print(json.dumps(results,indent=2))
        if not all(v.startswith("PASS:") for v in results.values()): raise SystemExit(1)
    server.shutdown()

if __name__=="__main__": main()
