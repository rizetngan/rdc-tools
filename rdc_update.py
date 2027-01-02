"""Read-only release discovery. Never downloads or executes an installer."""
from __future__ import annotations
import json
import platform
import re
import threading
import time
import urllib.request
import urllib.error
import urllib.parse
import socket
import ssl

REPO = "rizetngan/rdc-tools"
RELEASES = f"https://api.github.com/repos/{REPO}/releases"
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

def tls_context():
    # Keep system trust and supplement bundled CA certificates on frozen macOS.
    context = ssl.create_default_context()
    try:
        import certifi
        context.load_verify_locations(cafile=certifi.where())
    except (ImportError, OSError, ssl.SSLError):
        pass
    return context


def network_opener(proxy=None, redirect=None):
    handlers = [urllib.request.HTTPSHandler(context=tls_context())]
    if proxy:
        parsed = urllib.parse.urlsplit(proxy)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.port == 0:
            raise ValueError("invalid proxy")
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    if redirect is not None:
        handlers.append(redirect)
    return urllib.request.build_opener(*handlers)


class MetadataRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        p = urllib.parse.urlsplit(newurl)
        if p.scheme != "https" or p.hostname != "api.github.com" or p.username or p.password or p.port not in (None,443):
            raise ValueError("invalid metadata redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _read_json(opener, url, deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("metadata deadline")
    request = urllib.request.Request(url, headers={"Accept":"application/vnd.github+json","User-Agent":"RDC-Tools-update-check"})
    with opener.open(request, timeout=min(6, remaining)) as response:
        chunks, total = [], 0
        while True:
            if time.monotonic() >= deadline:
                raise TimeoutError("metadata deadline")
            chunk = response.read(65536)
            if not chunk:
                break
            total += len(chunk)
            if total > 2_000_000:
                raise ValueError("response too large")
            chunks.append(chunk)
    return json.loads(b"".join(chunks))


def fetch_releases(current=None, system=None, machine=None, proxy=None, *, timeout=10):
    """Small latest-stable request, with bounded pages for RC/compatibility."""
    deadline = time.monotonic() + timeout
    opener = network_opener(proxy, MetadataRedirect())
    system, machine = system or platform.system(), machine or platform.machine()
    installed = version_key(current)
    if installed and installed[3]:
        try:
            latest = _read_json(opener, RELEASES + "/latest", deadline)
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                raise
            latest = None
        if latest is not None:
            if not isinstance(latest, dict):
                raise ValueError("invalid latest release")
            if select_release([latest], current, system, machine)["state"] not in ("no_release", "unsupported"):
                return [latest]
    releases = []
    for page in range(1, 4):
        data = _read_json(opener, RELEASES + f"?per_page=10&page={page}", deadline)
        if not isinstance(data, list):
            raise ValueError("invalid releases")
        releases.extend(data)
        if len(data) < 10:
            break
    return releases


def _error_kind(exc):
    if isinstance(exc, urllib.error.HTTPError) and exc.code in (403, 429):
        return "rate_limit"
    reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
    if isinstance(reason, (TimeoutError, socket.timeout)):
        return "timeout"
    if isinstance(reason, ssl.SSLError):
        return "tls"
    return "network" if isinstance(exc, OSError) else "response"


class UpdateChecker:
    def __init__(self, current, proxy_getter=None, *, timeout=12):
        self.current=current
        self._proxy_getter=proxy_getter or (lambda:None)
        self.timeout=timeout
        self._lock=threading.Lock()
        self._result=None
        self._last=0.0
        self._proxy_key=None
        self._flight=None
        self._workers=0

    def proxy(self):
        value=self._proxy_getter()
        return value.strip() if isinstance(value,str) and value.strip() else None

    def _error(self, kind):
        return {"state":"error","error_kind":kind,"current":self.current}

    def _fetch(self, flight, proxy):
        try:
            system, machine=platform.system(),platform.machine()
            r=select_release(fetch_releases(self.current,system,machine,proxy,timeout=max(0.05,self.timeout-1)),self.current,system,machine)
            result={**r,"current":self.current}
        except Exception as exc:
            result=self._error(_error_kind(exc))
        with self._lock:
            self._workers-=1
            if self._flight is flight:
                flight["result"]=result
                self._result=result
                self._last=time.monotonic()
                self._flight=None
            flight["event"].set()

    def check(self,force=False):
        proxy=self.proxy()
        with self._lock:
            now=time.monotonic()
            if proxy!=self._proxy_key:
                self._proxy_key=proxy
                self._result=None
                if self._flight is not None:
                    self._flight["result"]=self._error("network")
                    self._flight["event"].set()
                    self._flight=None
            if self._flight is not None and now>=self._flight["deadline"]:
                self._flight["result"]=self._error("timeout")
                self._flight["event"].set()
                self._flight=None
            interval=3 if force else (60 if (self._result or {}).get("state")=="error" else INTERVAL)
            if self._result is not None and now-self._last<interval and self._flight is None:
                return dict(self._result)
            flight=self._flight
            if flight is None:
                # A stalled DNS/SSL call cannot exhaust threads or hold the UI forever.
                if self._workers>=2:
                    return self._error("timeout")
                flight={"event":threading.Event(),"deadline":now+self.timeout,"result":None}
                self._flight=flight
                self._workers+=1
                try:
                    threading.Thread(target=self._fetch,args=(flight,proxy),daemon=True,name="release-check").start()
                except RuntimeError:
                    self._workers-=1
                    self._flight=None
                    return self._error("network")
        flight["event"].wait(max(0,flight["deadline"]-time.monotonic()))
        with self._lock:
            if flight["result"] is None:
                flight["result"]=self._error("timeout")
                if self._flight is flight:
                    self._flight=None
                    self._result=flight["result"]
                    self._last=time.monotonic()
                flight["event"].set()
            return dict(flight["result"])

    def page(self):
        with self._lock:
            tag=(self._result or {}).get("tag","")
        return BASE+"/tag/"+tag if VERSION_RE.fullmatch(tag) else BASE
