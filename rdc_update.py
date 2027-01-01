"""Read-only release discovery. Never downloads or executes an installer."""
from __future__ import annotations
import json
import platform
import re
import threading
import time
import urllib.request

REPO = "rizetngan/rdc-tools"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
BASE = f"https://github.com/{REPO}/releases"
VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-rc\.(\d+))?$")
INTERVAL = 6 * 3600

def version_key(version):
    m = VERSION_RE.fullmatch(str(version))
    if not m:
        return None
    a,b,c,rc = m.groups()
    return (int(a),int(b),int(c),rc is None,int(rc or 0))

def select_release(releases, current, system, machine):
    installed = version_key(current)
    if installed is None:
        return {"state":"unsupported"}
    machine = machine.lower()
    if system == "Windows" and machine in ("amd64","x86_64"):
        suffix = "windows-x64-setup.exe"
    elif system == "Darwin" and machine in ("arm64","aarch64","x86_64","amd64"):
        suffix = "macos-" + ("arm64" if machine in ("arm64","aarch64") else "x64") + ".dmg"
    else:
        return {"state":"unsupported"}
    candidates = []
    for release in releases:
        tag = release.get("tag_name","")
        key = version_key(tag)
        if not key or release.get("draft") or (installed[3] and (release.get("prerelease") or not key[3])):
            continue
        name = "RDC-Tools-" + tag.lstrip("v") + "-" + suffix
        assets = {a.get("name"): a for a in release.get("assets",[]) if isinstance(a,dict)}
        if name not in assets or name+".sha256" not in assets:
            continue
        prefix = BASE+"/download/"+tag+"/"
        if assets[name].get("browser_download_url") != prefix+name or assets[name+".sha256"].get("browser_download_url") != prefix+name+".sha256":
            continue
        signed_update=False
        if system=="Darwin":
            updater="RDC-Tools-"+tag.lstrip("v")+"-"+suffix.removesuffix(".dmg")+".app.tar.gz"
            signed_update=all(n in assets and assets[n].get("browser_download_url")==prefix+n
                              for n in (updater,updater+".json",updater+".sig"))
        candidates.append((key,tag,signed_update))
    if not candidates:
        return {"state":"no_release"}
    key, tag, signed_update = max(candidates)
    return {"state":"available" if key > installed else ("current" if key == installed else "ahead"),"latest":tag.lstrip("v"),"tag":tag,"signed_update":signed_update}

def fetch_releases():
    request = urllib.request.Request(API,headers={"Accept":"application/vnd.github+json","User-Agent":"RDC-Tools-update-check"})
    with urllib.request.urlopen(request,timeout=10) as response:
        raw = response.read(2_000_001)
    if len(raw)>2_000_000:
        raise ValueError("response too large")
    releases = json.loads(raw)
    if not isinstance(releases,list):
        raise ValueError("invalid response")
    return releases

class UpdateChecker:
    def __init__(self,current):
        self.current=current
        self._lock=threading.Lock()
        self._result=None
        self._last=0.0
    def check(self,force=False):
        with self._lock:
            now=time.monotonic()
            interval=60 if force or (self._result or {}).get("state")=="error" else INTERVAL
            if self._result is not None and now-self._last<interval:
                return dict(self._result)
            try:
                result=select_release(fetch_releases(),self.current,platform.system(),platform.machine())
            except (OSError,ValueError,TypeError,KeyError,AttributeError):
                result={"state":"error"}
            self._last=time.monotonic()
            self._result={**result,"current":self.current}
            return dict(self._result)
    def page(self):
        with self._lock:
            tag=(self._result or {}).get("tag","")
        return BASE+"/tag/"+tag if VERSION_RE.fullmatch(tag) else BASE
