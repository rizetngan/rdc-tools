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
PATH="/settings/account"
TITLE="RDC identity UIA synthetic fixture"
HEAD='<!doctype html><meta charset="utf-8"><title>'+TITLE+'</title><style>body{font:16px sans-serif} main{margin:20px auto;width:600px} .row{display:flex;gap:30px;padding:15px}</style>'
def make(title,label,body):
    return HEAD+'<nav>unrelated@example.test</nav><main><h1>'+title+'</h1>'+body+'</main>'
ROW=lambda label,body: '<div class="row"><span>'+label+'</span>'+body+'</div>'
FIXTURES={
    "en":(make("Account","Email",ROW("Email","<span>current@example.test</span><button>Change</button>")+"<p>other@example.test</p>"),"current@example.test"),
    "zh":(make("账户","邮箱",ROW("邮箱","<span>current-cn@example.test</span><button>修改</button>")+"<p>unrelated@example.test</p>"),"current-cn@example.test"),
    "actual_zh_row":(make("账户","电子邮箱",ROW("电子邮箱","<span>与你的账户关联的电子邮箱地址</span><span>actual-row@example.test</span><button>修改</button>")),"actual-row@example.test"),
    "actual_en_row":(make("Account","Email",ROW("Email","<span>The email address associated with your account</span><span>actual-en@example.test</span><button>Change</button>")),"actual-en@example.test"),
    "wrong_description":(make("Account","Email",ROW("Email","<span>Other person</span><span>unrelated@example.test</span>")),None),
    "ambiguity":(make("Account","Email",ROW("Email","<span>first@example.test</span>")+ROW("Email","<span>second@example.test</span>")),None),
    "input":(make("Account","Email",ROW("Email",'<input value="hidden@example.test"><button>Change</button>')),None),
    "hidden":(make("Account","Email",ROW("Email",'<span hidden>hidden@example.test</span><button>Change</button>')),None),
    "no_account":(make("Other settings","Email",ROW("Email","<span>unrelated@example.test</span>")),None),
}
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        url=urlsplit(self.path)
        if url.path != PATH:
            self.send_error(404);return
        fixture=parse_qs(url.query).get("fixture",["en"])[0]
        if fixture not in FIXTURES:self.send_error(400);return
        body=FIXTURES[fixture][0].encode()
        self.send_response(200);self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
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
                    "/out:"+str(exe),*refs,str(ROOT/"tests/native_identity_probe.cs")],check=True)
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
    with tempfile.TemporaryDirectory(prefix="rdc-identity-uia-ci-",ignore_cleanup_errors=True) as path:
        folder=Path(path);exe,_=compile_fixture(folder)
        for name in ("chrome","msedge"):
            for fixture,(_,expected) in FIXTURES.items():
                label=name+"/"+fixture
                flow=secrets.token_urlsafe(18);profile=folder/(name+"-"+fixture);profile.mkdir()
                url=f"http://127.0.0.1:{server.server_port}{PATH}?fixture={fixture}#rdc-tools-import={flow}"
                proc=None
                try:
                    path=browser_path(name)
                    proc=subprocess.Popen([str(path),"--user-data-dir="+str(profile),"--no-first-run","--no-default-browser-check","--new-window",url])
                    hwnd=foreground_fixture(name);time.sleep(1.5)
                    for attempt in range(3):
                        r=subprocess.run([str(exe),flow],capture_output=True,timeout=20,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
                        out=json.loads(r.stdout.decode("utf-8-sig"))
                        if out.get("ok") or out.get("code")=="list": break
                        time.sleep(1.2)
                    if expected is None:
                        assert not out.get("ok") and out.get("code")=="list",out
                    else:
                        assert out.get("ok") and out.get("browser")==name and out.get("email")==expected,out
                        wrong=subprocess.run([str(exe),secrets.token_urlsafe(18)],capture_output=True,timeout=20,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
                        assert json.loads(wrong.stdout.decode("utf-8-sig")).get("code")=="url"
                    results[label]="PASS"
                except Exception as e:
                    results[label]="FAIL: "+str(e)
                    if "r" in locals(): print(label+" diagnostics: "+r.stderr.decode("utf-8",errors="replace")[-9000:])
                finally:
                    if proc is not None:subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],capture_output=True)
                    time.sleep(.8)
    print(json.dumps(results,indent=2))
    if not all(v=="PASS" for v in results.values()):raise SystemExit(1)
    server.shutdown()

if __name__=="__main__":main()
