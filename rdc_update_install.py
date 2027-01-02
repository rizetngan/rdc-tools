"""Explicit, user-initiated native update preparation. No automatic installation."""
from __future__ import annotations
import hashlib, json, os, platform, re, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path
import urllib.request, urllib.parse
from rdc_update import BASE, VERSION_RE, version_key, network_opener

MAX_PACKAGE = 250 * 1024 * 1024
ALLOWED = {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com", "github-releases.githubusercontent.com"}

class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urllib.parse.urlsplit(newurl)
        if parsed.scheme != "https" or parsed.hostname not in ALLOWED or parsed.username or parsed.password or parsed.port not in (None, 443):
            raise ValueError("更新下载地址异常")
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def download_asset(url, destination, limit, progress=None, opener=None):
    parsed = urllib.parse.urlsplit(url)
    if not url.startswith(BASE + "/download/") or parsed.hostname != "github.com" or parsed.query or parsed.fragment:
        raise ValueError("更新必须来自官方 GitHub 发布页")
    opener = opener or network_opener(redirect=SafeRedirect())
    request = urllib.request.Request(url, headers={"User-Agent":"RDC-Tools-update"})
    start = time.monotonic()
    with opener.open(request, timeout=15) as response, destination.open("xb") as out:
        length = int(response.headers.get("Content-Length", "0") or 0)
        if length < 0 or length > limit:
            raise ValueError("更新包大小超出限制")
        total = 0
        digest = hashlib.sha256()
        while True:
            if time.monotonic()-start > 300:
                raise TimeoutError("更新下载超时")
            chunk = response.read(256*1024)
            if not chunk: break
            total += len(chunk)
            if total>limit: raise ValueError("更新包大小超出限制")
            out.write(chunk);digest.update(chunk)
            if progress: progress(total,length)
        if not total or (length and total != length):
            raise ValueError("更新下载不完整")
    return digest.hexdigest()

def verify_checksum(content, name):
    if len(content)>4096:
        raise ValueError("校验文件异常")
    m=re.fullmatch(r"([a-fA-F0-9]{64})[ \t]+\*?([^\r\n]+)\r?\n?",content)
    if not m or m.group(2)!=name:
        raise ValueError("校验文件与更新包不匹配")
    return m.group(1).lower()

def installed_windows_exe():
    if platform.system()!="Windows" or platform.machine().lower() not in ("amd64","x86_64") or not getattr(sys,"frozen",False):
        return None
    try:
        base=Path(os.environ["LOCALAPPDATA"]) / "Programs" / "RDC Tools" / "app"
        exe=(base/"RDC Tools.exe").resolve(strict=True)
        if Path(sys.executable).resolve(strict=True)!=exe or base.resolve()!=base:
            return None
        return exe
    except (OSError,KeyError):
        return None

class AppUpdater:
    def __init__(self,checker,root,helper,proxy_getter=None):
        self.checker=checker;self.root=Path(root)/"updates";self.helper=Path(helper)
        self.lock=threading.Lock();self.progress={"state":"idle"};self.prepared=None
        self.proxy_getter=proxy_getter
    def available(self):
        if platform.system()=="Darwin":
            from rdc_mac_update import installed_bundle
            bundle=installed_bundle()
            return bool(bundle and (bundle/"Contents"/"MacOS"/"RDC Mac Update Worker").is_file())
        return bool(installed_windows_exe() and self.helper.is_file())
    def status(self):
        with self.lock:return dict(self.progress)
    def _set(self,**data):
        with self.lock:self.progress={**self.progress,**data}
    def _download(self,url,destination,limit,progress=None):
        if self.proxy_getter is None:
            return download_asset(url,destination,limit,progress)
        return download_asset(url,destination,limit,progress,opener=network_opener(self.proxy_getter(),SafeRedirect()))

    def prepare(self, expected_version):
        if not self.available():
            return {"ok":False,"error":"此安装方式暂不支持应用内更新，请从 GitHub 下载。"}
        with self.lock:
            if self.progress.get("state") in ("downloading","applying"):
                return {"ok":False,"error":"更新正在进行"}
            self.prepared=None;self.progress={"state":"downloading","received":0,"total":0}
        stage=None
        try:
            r=self.checker.check(True)
            tag=r.get("tag","");latest=r.get("latest","")
            if r.get("state")!="available" or latest!=expected_version or not VERSION_RE.fullmatch(tag) or version_key(latest)<=version_key(self.checker.current):
                raise ValueError("没有匹配的新版本，请重新检查更新")
            if platform.system()=="Darwin":
                return self._prepare_mac(r,tag,latest)
            name=f"RDC-Tools-{latest}-windows-x64-setup.exe"
            self.root.mkdir(parents=True,exist_ok=True)
            stage=Path(tempfile.mkdtemp(prefix="update-",dir=self.root))
            prefix=BASE+"/download/"+tag+"/"
            check=stage/(name+".sha256")
            self._download(prefix+name+".sha256",check,4096)
            expect=verify_checksum(check.read_text(encoding="utf-8"),name)
            setup=stage/name
            actual=self._download(prefix+name,setup,MAX_PACKAGE,lambda n,total:self._set(received=n,total=total))
            if actual!=expect:
                raise ValueError("安装包校验失败，原版本未修改")
            helper=stage/"RDC Update Worker.exe"
            shutil.copy2(self.helper,helper)
            with self.lock:
                self.prepared=(stage,helper,setup,expect,latest)
                self.progress={"state":"ready","latest":latest}
            return {"ok":True,"latest":latest}
        except (OSError,ValueError,TypeError,KeyError) as exc:
            if stage: shutil.rmtree(stage,ignore_errors=True)
            self._set(state="error")
            return {"ok":False,"error":"下载或校验失败，未修改旧版本。"+(" "+str(exc) if isinstance(exc,ValueError) else "")}
    def _prepare_mac(self,r,tag,latest):
        from rdc_mac_update import arch_name, package_name, verify_manifest, installed_bundle
        if r.get("signed_update") is not True:
            raise ValueError("此版本尚未提供签名更新包，请从 GitHub 下载")
        bundle=installed_bundle()
        if not bundle: raise ValueError("安装位置不支持直接更新")
        arch=arch_name()
        name=package_name(latest,arch)
        self.root.mkdir(parents=True,exist_ok=True)
        stage=Path(tempfile.mkdtemp(prefix="update-",dir=self.root))
        try:
            prefix=BASE+"/download/"+tag+"/"
            manifest=stage/(name+".json")
            signature=stage/(name+".sig")
            self._download(prefix+manifest.name,manifest,4096)
            self._download(prefix+signature.name,signature,2048)
            data=verify_manifest(manifest.read_bytes(),signature.read_bytes(),latest,arch)
            package=stage/name
            actual=self._download(prefix+name,package,MAX_PACKAGE,lambda n,total:self._set(received=n,total=total))
            if actual!=data["sha256"] or package.stat().st_size!=data["size"]:
                raise ValueError("更新包校验失败")
            helper=stage/"RDC Mac Update Worker"
            shutil.copy2(bundle/"Contents"/"MacOS"/helper.name,helper)
            with self.lock:
                self.prepared=(stage,helper,package,actual,latest)
                self.progress={"state":"ready","latest":latest}
            return {"ok":True,"latest":latest}
        except Exception:
            shutil.rmtree(stage,ignore_errors=True)
            raise

    def apply(self):
        with self.lock:
            if self.progress.get("state")!="ready" or not self.prepared:
                return {"ok":False,"error":"请先完成下载与校验"}
            stage,helper,setup,expect,latest=self.prepared
            self.progress={"state":"applying","latest":latest}
        try:
            if not self.available(): raise ValueError("安装路径已改变")
            # No shell; the independent worker verifies the payload again before handoff.
            if platform.system()=="Darwin":
                from rdc_mac_update import installed_bundle, clean_env
                bundle=installed_bundle()
                if bundle is None: raise ValueError("安装位置已改变")
                proc=subprocess.Popen([str(helper),"--apply",str(bundle),str(stage),str(os.getpid()),latest],
                                      cwd=str(stage),env=clean_env(),start_new_session=True,
                                      stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                deadline=time.monotonic()+180
            else:
                proc=subprocess.Popen([str(helper),"--apply",str(os.getpid()),latest,expect],cwd=str(stage),creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                deadline=time.monotonic()+12
            ready=stage/"worker-ready"
            while time.monotonic()<deadline:
                if ready.is_file():
                    (stage/"worker-commit").write_text("commit",encoding="ascii")
                    return {"ok":True}
                if proc.poll() is not None:break
                time.sleep(.1)
            raise ValueError("未能启动更新程序，当前应用不会退出")
        except (OSError,ValueError):
            self._set(state="error")
            return {"ok":False,"error":"未能启动更新程序，原版本未修改"}
