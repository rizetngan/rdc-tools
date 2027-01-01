"""Signed macOS update payload and transaction helpers (no account data access)."""
from __future__ import annotations
import base64
import hashlib
import json
import os
import platform
import posixpath
import plistlib
import re
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path, PurePosixPath
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature
from rdc_update import VERSION_RE, version_key

APP = "RDC Tools.app"
IDENTIFIER = "com.rizetngan.rdc-tools"
PUBLIC_KEY = b"""-----BEGIN PUBLIC KEY-----
MCowBQYDK2VwAyEA/5wQuZMs88hmb911Vg/INYZchlCt9XrHlygnBd2kX5E=
-----END PUBLIC KEY-----
"""
MAX_EXPANDED = 1200 * 1024 * 1024

def arch_name(machine=None):
    machine = (machine or platform.machine()).lower()
    return {"arm64":"arm64","aarch64":"arm64","x86_64":"x64","amd64":"x64"}.get(machine)

def package_name(version, arch):
    if not VERSION_RE.fullmatch(version) or version.startswith("v") or arch not in ("arm64","x64"):
        raise ValueError("Invalid update target")
    return f"RDC-Tools-{version}-macos-{arch}.app.tar.gz"

def digest(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()

def make_manifest(package, version, arch):
    package=Path(package)
    if package.name != package_name(version,arch):
        raise ValueError("Invalid package name")
    return (json.dumps({"schema":1,"repo":"rizetngan/rdc-tools","version":version,
                         "platform":"darwin","arch":arch,"asset":package.name,
                         "size":package.stat().st_size,"sha256":digest(package)},
                        sort_keys=True,separators=(",",":"))+"\n").encode("ascii")

def verify_manifest(raw, signature, version, arch, public_key=PUBLIC_KEY):
    if len(raw)>4096 or len(signature)>2048:
        raise ValueError("更新签名文件异常")
    try:
        key=serialization.load_pem_public_key(public_key)
        if not isinstance(key,Ed25519PublicKey): raise ValueError("wrong public key")
        key.verify(base64.b64decode(signature.strip(),validate=True),raw)
        data=json.loads(raw)
        expected={"schema":1,"repo":"rizetngan/rdc-tools","version":version,
                  "platform":"darwin","arch":arch,"asset":package_name(version,arch)}
        if set(data)!=set(expected)|{"size","sha256"} or any(data.get(k)!=v for k,v in expected.items()):
            raise ValueError("wrong update identity")
        if type(data["size"]) is not int or not 0<data["size"]<=250*1024*1024 or not re.fullmatch("[0-9a-f]{64}",data["sha256"]):
            raise ValueError("wrong size or digest")
        return data
    except (ValueError, TypeError, KeyError, InvalidSignature, AttributeError) as exc:
        raise ValueError("更新签名无效或与目标版本不匹配") from exc

def verify_payload(stage, version, arch, public_key=PUBLIC_KEY):
    name=package_name(version,arch)
    stage=Path(stage)
    data=verify_manifest((stage/(name+".json")).read_bytes(),(stage/(name+".sig")).read_bytes(),
                         version,arch,public_key)
    package=stage/name
    if package.is_symlink() or package.stat().st_size!=data["size"] or digest(package)!=data["sha256"]:
        raise ValueError("更新包完整性校验失败")
    return package

def safe_extract(package, destination):
    """Preflight every entry before extracting; no archive paths may escape the app."""
    destination=Path(destination)
    if not destination.is_dir() or any(destination.iterdir()):
        raise ValueError("更新解压目录不为空")
    with tarfile.open(package,"r:gz") as archive:
        members=archive.getmembers()
        seen={}; total=0
        if len(members)>30000: raise ValueError("更新包文件过多")
        for m in members:
            name=m.name
            p=PurePosixPath(name)
            if not name or p.is_absolute() or not p.parts or p.parts[0]!=APP or ".." in p.parts or "\\" in name or str(p)!=name:
                raise ValueError("更新包含异常路径")
            key=name.casefold()
            if key in seen: raise ValueError("更新包含重复路径")
            seen[key]=m
            if not (m.isdir() or m.isfile() or m.issym() or m.islnk()):
                raise ValueError("更新包含不支持的文件类型")
            total+=m.size
            if total>MAX_EXPANDED: raise ValueError("更新包解压大小超限")
            if m.issym() or m.islnk():
                target=m.linkname
                tp=PurePosixPath(target)
                resolved=posixpath.normpath(posixpath.join(str(p.parent),target) if m.issym() else target)
                if tp.is_absolute() or "\\" in target or not (resolved==APP or resolved.startswith(APP+"/")):
                    raise ValueError("更新包含越界链接")
        for m in members:
            for parent in PurePosixPath(m.name).parents:
                entry=seen.get(str(parent).casefold())
                if entry and not entry.isdir(): raise ValueError("更新链接下存在文件")
            if m.islnk():
                target=seen.get(m.linkname.casefold())
                if not target or not target.isfile(): raise ValueError("硬链接目标异常")
        archive.extractall(destination,members=members,filter="data")
    app=destination/APP
    if app.is_symlink() or not app.is_dir():
        raise ValueError("更新包缺少应用")
    return app

def bundle_info(bundle):
    bundle=Path(bundle)
    with (bundle/"Contents"/"Info.plist").open("rb") as f:
        info=plistlib.load(f)
    if info.get("CFBundleIdentifier")!=IDENTIFIER or info.get("CFBundleExecutable")!="RDC Tools":
        raise ValueError("应用标识不匹配")
    exe=bundle/"Contents"/"MacOS"/"RDC Tools"
    if exe.is_symlink() or not exe.is_file() or not os.access(exe,os.X_OK):
        raise ValueError("应用程序不可执行")
    return exe

def installed_bundle():
    if sys.platform!="darwin" or not getattr(sys,"frozen",False) or not arch_name(): return None
    try:
        exe=Path(sys.executable).resolve(strict=True)
        bundle=exe.parents[2]
        if bundle.name!=APP or "/AppTranslocation/" in str(bundle) or not os.access(bundle.parent,os.W_OK|os.X_OK):
            return None
        if bundle_info(bundle)!=exe: return None
        return bundle
    except (OSError,ValueError,KeyError,IndexError,plistlib.InvalidFileException):
        return None

def clean_env():
    # Onefile helper and app must start independent PyInstaller bootloaders.
    env=dict(os.environ)
    env["PYINSTALLER_RESET_ENVIRONMENT"]="1"
    return env

def smoke(bundle, version, stage):
    exe=bundle_info(bundle)
    subprocess.run(["/usr/bin/codesign","--verify","--deep","--strict",str(bundle)],
                   check=True,timeout=60,capture_output=True)
    report=Path(stage)/"mac-smoke.json"
    report.unlink(missing_ok=True)
    subprocess.run([str(exe),"--smoke-test",str(report)],env=clean_env(),check=True,timeout=90,
                   stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    data=json.loads(report.read_text("utf-8"))
    if not data.get("ok") or data.get("version")!=version or data.get("platform")!="darwin":
        raise ValueError("新版启动检查失败")

def process_path(pid):
    import ctypes
    lib=ctypes.CDLL("/usr/lib/libproc.dylib")
    buf=ctypes.create_string_buffer(4096)
    length=lib.proc_pidpath(int(pid),buf,len(buf))
    return Path(os.fsdecode(buf.value)).resolve() if length>0 else None

def wait_until(predicate, seconds):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        if predicate(): return True
        time.sleep(.15)
    return False

def restart(bundle, stage, version):
    marker=stage/"restart-ready"
    marker.unlink(missing_ok=True)
    # CI-only diagnostics use synthetic data; real user launches do not retain app output.
    diagnostic=(stage/"restart-ci.log").open("wb") if os.environ.get("GITHUB_ACTIONS")=="true" else None
    try:
        proc=subprocess.Popen([str(bundle_info(bundle)),"--update-restart",str(marker)],
                              env=clean_env(),start_new_session=True,
                              stdout=diagnostic or subprocess.DEVNULL,stderr=diagnostic or subprocess.DEVNULL)
    finally:
        if diagnostic: diagnostic.close()
    def ready():
        if proc.poll() is not None: return True
        try: return marker.read_text("utf-8")==version
        except OSError: return False
    if wait_until(ready,60) and proc.poll() is None: return True
    if diagnostic:
        print("mac restart process exit:",proc.poll(),"; frontend receipt:",marker.is_file(),flush=True)
        print((stage/"restart-ci.log").read_text(encoding="utf-8",errors="replace")[-6000:],flush=True)
    # Only the exact process started above, never another RDC client.
    if proc.poll() is None:
        proc.terminate()
        try: proc.wait(timeout=5)
        except subprocess.TimeoutExpired: proc.kill();proc.wait(timeout=5)
    return False

def transaction(bundle, incoming, backup, stage, version, launcher=restart):
    """Rename within one filesystem; keep rollback on success, restore on failure."""
    bundle=Path(bundle);incoming=Path(incoming);backup=Path(backup)
    if backup.exists() or backup.is_symlink(): raise ValueError("回退位置已存在")
    bundle.rename(backup)
    try:
        incoming.rename(bundle)
        if not launcher(bundle,stage,version): raise RuntimeError("新版窗口未能启动")
    except BaseException:
        if bundle.exists():
            bundle.rename(incoming)
        backup.rename(bundle)
        raise

def worker(bundle, stage, pid, version, public_key=PUBLIC_KEY):
    stage=Path(stage).resolve(strict=True); bundle=Path(bundle).resolve(strict=True)
    if bundle.name!=APP or "/AppTranslocation/" in str(bundle) or pid<=1:
        raise ValueError("更新路径异常")
    if process_path(pid)!=bundle_info(bundle): raise ValueError("原应用身份不匹配")
    arch=arch_name()
    package=verify_payload(stage,version,arch,public_key)
    sibling=Path(tempfile.mkdtemp(prefix=".rdc-update-",dir=bundle.parent))
    try:
        incoming=safe_extract(package,sibling)
        smoke(incoming,version,stage)
        (stage/"worker-ready").write_text("ready",encoding="ascii")
        if not wait_until(lambda:(stage/"worker-commit").is_file(),25):
            raise ValueError("更新未确认")
        if not wait_until(lambda:process_path(pid)!=bundle_info(bundle),45):
            raise RuntimeError("原应用未退出")
        backup=bundle.parent/(".RDC Tools.rollback-"+sibling.name.removeprefix(".rdc-update-"))
        try:
            transaction(bundle,incoming,backup,stage,version)
        except Exception:
            # The old app is restored by transaction; restart normally.
            if bundle.is_dir() and not backup.exists():
                subprocess.Popen([str(bundle_info(bundle))],env=clean_env(),start_new_session=True,
                                 stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            raise
        (stage/"result.txt").write_text("success",encoding="ascii")
    finally:
        import shutil
        shutil.rmtree(sibling,ignore_errors=True)

def main():
    if sys.argv[1:]==["--self-test"]:
        key=serialization.load_pem_public_key(PUBLIC_KEY)
        assert isinstance(key,Ed25519PublicKey) and arch_name()
        return
    if len(sys.argv)!=6 or sys.argv[1]!="--apply":
        raise SystemExit(2)
    stage=Path(sys.argv[3])
    try:
        worker(sys.argv[2],stage,int(sys.argv[4]),sys.argv[5])
    except Exception as exc:
        try:
            (stage/"result.txt").write_text("failed: "+type(exc).__name__,encoding="utf-8")
        except OSError: pass
        if (stage/"worker-commit").is_file():
            subprocess.run(["/usr/bin/osascript","-e",'display alert "RDC Tools 更新未完成" message "请重新打开原版本或从 GitHub 下载新版。"'],timeout=120,check=False)
        raise SystemExit(1)

if __name__=="__main__":
    main()
