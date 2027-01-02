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
from urllib.parse import urlsplit, parse_qs

ROOT=Path(__file__).resolve().parents[1]
PATH="/settings/plugins-settings/plugin_asdk_app_6a057d268ebc81919918d37eec718425"
TITLE="RDC UIA fixture"
EXPECTED=["one@example.test","two@example.test"]+[f"user{i}@example.test" for i in range(3,10)]
ZH_EXPECTED=["ridge_user@example.test","north42@alpha.test","123456@beta.test","value_42@beta.test","forest@alpha.test","11111@delta.test","65@delta.test","linux@delta.test","999@delta.test"]
ROWS="".join(f'<div role="listitem"><span>{email}</span><span>{"Primary" if i==0 else "Personal" if i%3==0 else ""}</span></div>'
             for i,email in enumerate(EXPECTED))
HTML=f"""<!doctype html><meta charset=utf-8><title>{TITLE}</title><style>span{{display:block}}</style>
<nav>other@example.test</nav><main><div>Remote Desktop Commander</div><h1>Remote Desktop Commander</h1>
<h2>Connected accounts</h2><div role=list>{ROWS}</div>
<button>Connect another account</button><p>ignore@example.test</p></main>"""
# Realistic Chinese account settings structure: long side navigation, three
# data shapes (named workspace, account-only, mixed Chinese/English labels),
# repeated avatar initials, nested flex rows, and unrelated addresses outside.
ZH_ROWS="".join(
    f'<div class="row"><span class="avatar" aria-hidden="true">{email[0].upper()}</span>'
    f'<div class="details"><div class="account">{email}</div>'
    f'<div class="role">{("Primary" if i==0 else "个人" if i in (3,7) else "")}</div></div>'
    f'<button aria-label="更多选项">⋯</button></div>'
    for i,email in enumerate(ZH_EXPECTED))
ZH_HTML=f"""<!doctype html><html lang="zh-CN"><meta charset=utf-8><title>{TITLE}</title>
<style>
body{{display:flex;background:#111;color:white;font:16px sans-serif;margin:0}}
nav{{width:210px;padding:20px;flex-shrink:0}} main{{width:760px;margin:20px auto}}
.row{{display:flex;align-items:center;gap:12px;padding:9px;border-top:1px solid #444}}
.avatar{{width:32px;height:32px;border-radius:50%;display:grid;place-items:center;background:#315bbb}}
.details{{flex:1}} .role{{font-size:14px}} button{{background:#222;color:white}}
</style>
<nav>{'<div>设置与账户</div>'*35}<p>sidebar@example.test</p></nav>
<main><div>插件设置 / Remote Desktop Commander</div><h1>Remote Desktop Commander</h1><p>权限：全部允许</p>
<h2>已连接的账户</h2><section>{ZH_ROWS}</section><button>连接另一个账户</button>
<h2>关于</h2><p>unrelated@example.test</p></main></html>"""
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        url=urlsplit(self.path)
        if url.path != PATH:
            self.send_error(404); return
        fixture=parse_qs(url.query).get("fixture",["en"])[0]
        html={"en":HTML,"zh":ZH_HTML,"missing":ZH_HTML.replace("连接另一个账户","其他操作")}.get(fixture)
        if html is None: self.send_error(400); return
        body=html.encode()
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

def overlay_click(overlay,flow,expected_hwnd,expected):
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
                    assert result.get("ok") and result.get("emails")==expected,result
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
        # Firefox first-run legal/onboarding UI blocked the previous fixture.
        # Do not bypass consent or silently report compatibility.
        results["firefox"]="SKIP: native compatibility unverified; use manual fallback pending a normally initialized test profile"
        for name in ("chrome","msedge"):
            for fixture,expected in (("en",EXPECTED),("zh",ZH_EXPECTED),("missing",None)):
                label=name+"/"+fixture
                flow=secrets.token_urlsafe(18);profile=folder/(name+"-"+fixture);profile.mkdir()
                url=f"http://127.0.0.1:{server.server_port}{PATH}?fixture={fixture}#rdc-tools-import={flow}"
                proc=None
                try:
                    path=browser_path(name)
                    args=[str(path),"--user-data-dir="+str(profile),"--no-first-run","--no-default-browser-check","--new-window",url]
                    proc=subprocess.Popen(args)
                    hwnd=foreground_fixture(name)
                    time.sleep(1.5)
                    out=None
                    for attempt in range(3):
                        r=subprocess.run([str(exe),flow],capture_output=True,timeout=20,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
                        out=json.loads(r.stdout.decode("utf-8-sig"))
                        if out.get("ok") or expected is None: break
                        print(label+" fixture diagnostics: "+r.stderr.decode("utf-8",errors="replace")[-12000:])
                        time.sleep(1.2)
                    if expected is None:
                        assert out and not out.get("ok") and out.get("code")=="list",out
                        results[label]="PASS: missing end boundary rejected"
                        continue
                    if not (out and out.get("ok") and out.get("browser")==name and out.get("emails")==expected):
                        print(label+" fixture diagnostics: "+r.stderr.decode("utf-8",errors="replace")[-12000:])
                        raise AssertionError(out)
                    # Wrong session marker must fail without reading the list.
                    wrong=subprocess.run([str(exe),secrets.token_urlsafe(18)],capture_output=True,timeout=20,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
                    wrong_result=json.loads(wrong.stdout.decode("utf-8-sig"))
                    assert not wrong_result.get("ok") and wrong_result.get("code")=="url",wrong_result
                    overlay_click(overlay,flow,hwnd,expected)
                    results[label]="PASS: exact nine accounts, marked URL, no-focus overlay, wrong marker rejected"
                except Exception as e:
                    results[label]="FAIL: "+str(e)
                finally:
                    if proc is not None:
                        subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],capture_output=True)
                    time.sleep(.8)
        print(json.dumps(results,indent=2))
        if not all(v.startswith("PASS:") for k,v in results.items() if k!="firefox"): raise SystemExit(1)
    server.shutdown()

if __name__=="__main__": main()
