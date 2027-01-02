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
ACCOUNT="/settings/account"
DETAIL="/settings/plugins-settings/plugin_asdk_app_6a057d268ebc81919918d37eec718425"
TITLE="RDC native full-flow fixture"
HEAD='<!doctype html><meta charset="utf-8"><title>'+TITLE+'</title><style>body{font:16px sans-serif}span{display:block}</style>'
VISITED=set()
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        url=urlsplit(self.path)
        qs=parse_qs(url.query)
        case=qs.get("case",["stable"])[0]
        key=qs.get("key",["a"])[0]
        if url.path==ACCOUNT:
            email="first@example.test"
            scope="Personal Workspace"
            if key in VISITED and case=="changed_email":email="second@example.test"
            if key in VISITED and case=="changed_workspace":scope="Other Workspace"
            page=HEAD+'<main><h1>Account</h1><div><span>Email</span><span>The email address associated with your account</span><span>'+email+'</span></div><div><span>Current workspace</span><span>'+scope+'</span></div></main>'
        elif url.path==DETAIL:
            if case=="slow_render":time.sleep(1.25)
            VISITED.add(key)
            page=HEAD+'<main><h1>Remote Desktop Commander</h1><h2>Connected accounts</h2><div role=list><div role=listitem><span>one@example.test</span></div><div role=listitem><span>two@example.test</span></div></div><button>Connect another account</button></main>'
        else:
            self.send_error(404);return
        body=page.encode()
        self.send_response(200);self.send_header("Content-Type","text/html; charset=utf-8");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
    def log_message(self,*args):pass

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
                    "/out:"+str(exe),*refs,str(ROOT/"native-import/ReadGptFlow.cs")],check=True)
    overlay=folder/"ReaderOverlay.exe"
    subprocess.run([str(csc),"/nologo","/target:exe","/platform:anycpu","/codepage:65001",
                    "/out:"+str(overlay),str(ROOT/"native-import/ReaderOverlay.cs")],check=True)
    return exe, overlay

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
    with tempfile.TemporaryDirectory(prefix="rdc-native-flow-ci-",ignore_cleanup_errors=True) as path:
        folder=Path(path);exe,_=compile_fixture(folder)
        for name in ("chrome","msedge"):
            for case in ("stable","slow_render","changed_email","changed_workspace"):
                label=name+"/"+case
                flow=secrets.token_urlsafe(18);profile=folder/(name+"-"+case);profile.mkdir()
                url=f"http://127.0.0.1:{server.server_port}{ACCOUNT}?case={case}&key={name}-{case}#rdc-tools-import={flow}"
                proc=None;r=None
                try:
                    proc=subprocess.Popen([str(browser_path(name)),"--user-data-dir="+str(profile),"--no-first-run","--no-default-browser-check","--new-window",url])
                    hwnd=foreground_fixture(name);time.sleep(1.5)
                    r=subprocess.run([str(exe),flow],capture_output=True,timeout=70,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
                    out=json.loads(r.stdout.decode("utf-8-sig"))
                    if case in ("stable","slow_render"):
                        assert out.get("ok") and out.get("browser")==name and out.get("emails")==["one@example.test","two@example.test"] and out.get("identity")==dict(email="first@example.test",workspace="Personal Workspace",workspace_visible=True),out
                    else:
                        assert not out.get("ok") and out.get("code")=="changed",out
                    results[label]="PASS"
                except Exception as e:
                    results[label]="FAIL: "+str(e)
                    if r is not None:print(label+" diagnostics: "+r.stderr.decode("utf-8",errors="replace")[-10000:])
                finally:
                    if proc is not None:subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],capture_output=True)
                    time.sleep(.7)
    print(json.dumps(results,indent=2))
    if not all(v=="PASS" for v in results.values()):raise SystemExit(1)
    server.shutdown()

if __name__=="__main__":main()
