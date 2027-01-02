"""App-private, pinned Node.js runtime. No system installation or PATH mutation."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import uuid
import zipfile

NODE_VERSION = "22.24.0"
# Official Node.js security LTS release, SHA-256 values from the signed SHASUMS
# published at https://nodejs.org/en/blog/release/v22.24.0
_HASHES = {
    ("Windows", "x64"): "4263b6f719b291ceec663d4416100e745429f3981e76eb97d362409e635e3366",
    ("Darwin", "arm64"): "3c50870c74752340f1413be9b5005f1b1d71dbbe8e1a890a9425568614a75b5b",
    ("Darwin", "x64"): "c31d8e8e0312aa534472f9bbc08745cc00df11ec32038a29a52c34a486478741",
}
MAX_ARCHIVE = 150 * 1024 * 1024
MAX_EXPANDED = 512 * 1024 * 1024


@dataclass(frozen=True)
class Distribution:
    folder: str
    filename: str
    sha256: str
    node_rel: str
    npm_rel: str


def distribution(system=None, machine=None):
    system = system or platform.system()
    machine = (machine or platform.machine()).lower()
    arch = {"amd64": "x64", "x86_64": "x64", "x64": "x64",
            "arm64": "arm64", "aarch64": "arm64"}.get(machine)
    # The Windows app is an x64 executable (also usable in x64 emulation).
    if system == "Windows":
        arch = "x64"
    if (system, arch) not in _HASHES:
        raise ValueError("Unsupported bundled Node.js platform")
    stem = f"node-v{NODE_VERSION}-" + ("win-" if system == "Windows" else "darwin-") + arch
    return Distribution(stem, stem + (".zip" if system == "Windows" else ".tar.gz"),
                        _HASHES[(system, arch)],
                        "node.exe" if system == "Windows" else "bin/node",
                        "node_modules/npm/bin/npm-cli.js" if system == "Windows" else "lib/node_modules/npm/bin/npm-cli.js")


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def stage_archive(destination, spec=None):
    """Build-time only: fetch exact official archive, fail closed on mismatch."""
    spec = spec or distribution()
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    final = destination / spec.filename
    if final.is_file() and final.stat().st_size <= MAX_ARCHIVE and digest(final) == spec.sha256:
        return final
    tmp = destination / (spec.filename + ".part-" + uuid.uuid4().hex)
    try:
        request = urllib.request.Request(
            f"https://nodejs.org/dist/v{NODE_VERSION}/{spec.filename}",
            headers={"User-Agent": "RDC-Tools-native-build"})
        total = 0
        with urllib.request.urlopen(request, timeout=60) as response, tmp.open("xb") as out:
            from urllib.parse import urlsplit
            target = urlsplit(response.geturl())
            if target.scheme != "https" or target.hostname != "nodejs.org" or target.username or target.password:
                raise ValueError("Unexpected Node archive redirect")
            while chunk := response.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_ARCHIVE:
                    raise ValueError("Node archive too large")
                out.write(chunk)
        if digest(tmp) != spec.sha256:
            raise ValueError("Official Node archive SHA-256 mismatch")
        os.replace(tmp, final)
        return final
    finally:
        tmp.unlink(missing_ok=True)


def bundled_archive(spec=None):
    """Explicit native bundle path; never consult search paths in a shipped app."""
    spec = spec or distribution()
    exe = Path(sys.executable)
    if sys.platform == "darwin":
        root = exe.parent.parent / "Resources"
    else:
        root = exe.parent
    return root / "node-runtime" / spec.filename


def _member(name, spec):
    # Official archives use a single versioned directory. Reject traversal,
    # absolute paths, Windows drive/ADS syntax, and ambiguous separators.
    p = PurePosixPath(name)
    if not p.parts or p.parts[0] != spec.folder or p.is_absolute() or ".." in p.parts or "\\" in name or ":" in name:
        raise ValueError("Invalid Node archive path")
    return p


def _extract(archive, dest, spec):
    total = 0
    with Path(archive).open("rb") as source:
        if not 0 < os.fstat(source.fileno()).st_size <= MAX_ARCHIVE:
            raise ValueError("Invalid Node archive size")
        if hashlib.file_digest(source, "sha256").hexdigest() != spec.sha256:
            raise ValueError("Bundled Node archive integrity check failed")
        source.seek(0)
        if spec.filename.endswith(".zip"):
            with zipfile.ZipFile(source) as z:
                entries = z.infolist()
                if len(entries) > 50000:
                    raise ValueError("Node archive has too many entries")
                for item in entries:
                    _member(item.filename, spec)
                    mode = (item.external_attr >> 16) & 0o170000
                    if mode == 0o120000:
                        raise ValueError("Unexpected ZIP symlink")
                    total += item.file_size
                    if total > MAX_EXPANDED:
                        raise ValueError("Node archive expansion too large")
                z.extractall(dest)
        else:
            with tarfile.open(fileobj=source, mode="r:gz") as tar:
                entries = tar.getmembers()
                if len(entries) > 50000:
                    raise ValueError("Node archive has too many entries")
                for item in entries:
                    _member(item.name, spec)
                    total += item.size
                    if total > MAX_EXPANDED:
                        raise ValueError("Node archive expansion too large")
                    if not (item.isfile() or item.isdir() or item.issym() or item.islnk()):
                        raise ValueError("Unexpected Node archive member")
                # data filter preserves safe relative npm/npx links, rejects
                # traversal via links, devices, and extraction outside dest.
                tar.extractall(dest, members=entries, filter="data")
    return dest / spec.folder


def _paths(root, spec):
    node, npm = root / spec.node_rel, root / spec.npm_rel
    if not node.is_file() or node.is_symlink() or not npm.is_file() or npm.is_symlink():
        raise ValueError("Bundled Node/npm missing")
    if not (root / "LICENSE").is_file():
        raise ValueError("Bundled Node license missing")
    return node, npm


def _cached(root, spec):
    try:
        if root.is_symlink():
            return None
        marker = json.loads((root / ".rdc-node-verified.json").read_text("ascii"))
        node, npm = _paths(root, spec)
        if marker != {"archive": spec.sha256, "node": digest(node), "npm": digest(npm)}:
            return None
        return node, npm
    except (OSError, ValueError):
        return None


def prepare(data_dir, archive=None, spec=None):
    """Stage a verified runtime outside the replaceable app into per-user data.

    Existing versioned directories are never overwritten or deleted. A running
    agent and its npm files therefore survive app updates and rollback.
    """
    spec = spec or distribution()
    archive = Path(archive) if archive is not None else bundled_archive(spec)
    cache = Path(data_dir) / "node-runtime"
    cache.mkdir(parents=True, exist_ok=True)
    primary = cache / (spec.folder + "-" + spec.sha256[:12])
    candidates = [primary] + sorted(cache.glob(primary.name + "-repair-*"))[-8:]
    for root in candidates:
        found = _cached(root, spec)
        if found:
            return found
    with tempfile.TemporaryDirectory(prefix=".staging-", dir=cache) as directory:
        root = _extract(archive, Path(directory), spec)
        node, npm = _paths(root, spec)
        (root / ".rdc-node-verified.json").write_text(json.dumps({"archive": spec.sha256, "node": digest(node), "npm": digest(npm)}), encoding="ascii")
        # Rename the completed directory; concurrent readers see all or nothing.
        if not primary.exists():
            try:
                root.rename(primary)
                return _paths(primary, spec)
            except OSError:
                found = _cached(primary, spec)
                if found:
                    return found
        repaired = primary.with_name(primary.name + "-repair-" + uuid.uuid4().hex)
        root.rename(repaired)
        return _paths(repaired, spec)


def isolated_environment(directory):
    """Synthetic smoke environment only. No user's npm configuration is read."""
    env = os.environ.copy()
    for key in list(env):
        if key.lower().startswith("npm_config_") or key in (
                "NODE_OPTIONS", "NODE_PATH", "NODE_USE_ENV_PROXY", "HTTP_PROXY",
                "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
            env.pop(key, None)
    env.update(PATH="", HOME=str(directory), USERPROFILE=str(directory),
               npm_config_userconfig=str(Path(directory)/"empty.npmrc"),
               npm_config_cache=str(Path(directory)/"npm-cache"))
    return env


def inspect_versions(node, npm, env):
    flags = 0x08000000 if os.name == "nt" else 0
    def run(args):
        return subprocess.run([str(node), *map(str, args)], check=True, timeout=15,
                              capture_output=True, text=True, env=env, creationflags=flags).stdout.strip()
    node_version = run(["--version"])
    npm_version = run([npm, "--version"])
    if node_version != "v" + NODE_VERSION or not npm_version or not npm_version[0].isdigit():
        raise RuntimeError("Unexpected bundled Node/npm version")
    return node_version, npm_version


# Reuse only supported LTS lines at or beyond the security baseline shipped
# on 2026-12-09; newer untested major versions use the bundled runtime.
SYSTEM_MINIMUM = {22: (22,24,0), 24: (24,24,0)}


def _system_candidates():
    name="node.exe" if os.name=="nt" else "node"
    found=[]
    candidate=shutil.which(name)
    if candidate:
        found.append(Path(candidate))
    if os.name=="nt":
        folders=[Path(os.environ.get("ProgramFiles","C:/Program Files"))/"nodejs",
                 Path(os.environ.get("LOCALAPPDATA",str(Path.home()/"AppData"/"Local")))/"Programs"/"nodejs"]
        nvm=os.environ.get("NVM_SYMLINK")
        if nvm:
            folders.append(Path(nvm))
    else:
        folders=[Path("/opt/homebrew/bin"), Path("/usr/local/bin"),Path.home()/".local"/"bin",
                 Path("/opt/local/bin"),Path("/usr/bin"),Path.home()/".nvm"/"current"/"bin"]
    found.extend(folder/name for folder in folders)
    return found


def _npm_candidates(original, resolved):
    roots=(resolved.parent, original.parent)
    for root in roots:
        yield root/"node_modules"/"npm"/"bin"/"npm-cli.js"
        yield root.parent/"lib"/"node_modules"/"npm"/"bin"/"npm-cli.js"
        # Homebrew may ship npm as a separate adjacent symlink.
        for name in ("npm","npx"):
            try:
                target=(root/name).resolve(strict=True)
                if target.name in ("npm-cli.js","npx-cli.js"):
                    yield target.with_name("npm-cli.js")
            except OSError:
                pass


def _compatible_identity(identity):
    m=re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)",str(identity.get("version","")))
    if not m or not identity.get("lts"):
        return False
    version=tuple(map(int,m.groups()))
    minimum=SYSTEM_MINIMUM.get(version[0])
    if not minimum or version<minimum:
        return False
    spec=distribution()
    expected_arch="arm64" if "darwin-arm64" in spec.folder else "x64"
    expected_platform="win32" if os.name=="nt" else "darwin"
    return identity.get("arch")==expected_arch and identity.get("platform")==expected_platform


def find_system_runtime(candidates=None):
    """Return a verified (node,npm-cli) pair or None, without modifying system state.

    The app always ships its own fallback; detection is bounded to PATH and a
    handful of normal installation locations. The probe is offline and isolated
    from user npm configuration. An incompatible/incomplete installation is
    ignored instead of forcing the user to update it.
    """
    seen=set()
    with tempfile.TemporaryDirectory(prefix="rdc-node-probe-") as temp:
        env=isolated_environment(temp)
        env.update(npm_config_globalconfig=str(Path(temp)/"empty-global.npmrc"),
                   npm_config_update_notifier="false",npm_config_offline="true")
        flags=0x08000000 if os.name=="nt" else 0
        for original in (candidates if candidates is not None else _system_candidates()):
            original=Path(original)
            try:
                node=original.resolve(strict=True)
                if node in seen or not node.is_file():
                    continue
                seen.add(node)
                env["PATH"]=str(node.parent)
                raw=subprocess.run([str(node),"-p","JSON.stringify({version:process.version,arch:process.arch,platform:process.platform,lts:process.release.lts||''})"],
                                   env=env,check=True,capture_output=True,text=True,timeout=3,creationflags=flags)
                if not _compatible_identity(json.loads(raw.stdout)):
                    continue
                for p in _npm_candidates(original,node):
                    if not p.is_file():
                        continue
                    npm=p.resolve()
                    result=subprocess.run([str(node),str(npm),"--version"],env=env,check=True,
                                          capture_output=True,text=True,timeout=4,creationflags=flags)
                    if re.fullmatch(r"\d+\.\d+\.\d+(?:[-+][\w.-]+)?",result.stdout.strip()):
                        return node,npm
            except (OSError,ValueError,subprocess.SubprocessError):
                continue
    return None


def include_in_bundle(resource_dir, download_dir):
    """Copy the original verified distribution, plus an accessible license."""
    spec = distribution()
    archive = stage_archive(download_dir, spec)
    destination = Path(resource_dir) / "node-runtime"
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copy2(archive, destination / spec.filename)
    if spec.filename.endswith(".zip"):
        with zipfile.ZipFile(archive) as z:
            license_text = z.read(spec.folder + "/LICENSE")
    else:
        with tarfile.open(archive, "r:gz") as t:
            with t.extractfile(spec.folder + "/LICENSE") as f:
                license_text = f.read(1024 * 1024)
    if not license_text:
        raise ValueError("Node license missing")
    (destination / "LICENSE-Node.js.txt").write_bytes(license_text)
    print("Included verified Node.js", NODE_VERSION, spec.filename, spec.sha256)


def smoke_managed_runtime():
    """Run the actual packaged no-system-Node path using an isolated fake CLI."""
    import time
    from rdc_runtime import ManagedRuntime, DEFAULT_AGENT_VERSION, PACKAGE
    if not getattr(sys, "frozen", False):
        return {"bundled_node": "source", "bundled_npm": "source"}
    with tempfile.TemporaryDirectory(prefix="rdc-node-smoke-") as temp:
        data = Path(temp) / "userdata"
        data.mkdir()
        archive = bundled_archive()
        if not archive.is_file() or not (archive.parent / "LICENSE-Node.js.txt").is_file():
            raise RuntimeError("Packaged Node archive/license missing")
        node, npm = prepare(data)
        env = isolated_environment(temp)
        node_version, npm_version = inspect_versions(node, npm, env)
        r = ManagedRuntime(data)
        # Explicit fixture only; never inspect or stop external live clients.
        r.external = lambda: []
        base = r.client_root / DEFAULT_AGENT_VERSION / "node_modules" / "@wonderwhy-er" / "desktop-commander"
        (base / "dist").mkdir(parents=True)
        (base / "package.json").write_text(json.dumps({"name": PACKAGE, "version": DEFAULT_AGENT_VERSION,
                                                "bin": {"desktop-commander": "dist/index.js"}}), encoding="utf-8")
        (base / "dist" / "index.js").write_text(
            "if(process.argv[2]!=='remote'||process.env.NODE_USE_ENV_PROXY!=='1')process.exit(2);"
            "console.log('Device ready (device fixture-device)');setInterval(()=>{},1000);", encoding="utf-8")
        original = os.environ.copy()
        try:
            os.environ.clear()
            os.environ.update(env)
            # If the packaged route touches the system lookup, fail hard.
            def no_system_node():
                raise AssertionError("Packaged launch tried system Node lookup")
            r._npx_and_node = no_system_node
            r._system_runtime = lambda: None
            assert r.start(proxy="http://127.0.0.1:1").get("started")
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline and not r.ready("fixture-device"):
                time.sleep(.05)
            assert r.ready("fixture-device"), "Synthetic bundled remote not ready"
            own = r.owned()
            assert own and Path(own.exe()).resolve() == node.resolve()
            assert r.start().get("already_running")
            # Reusing a verified cache does not need the packaged file again.
            assert prepare(data, archive=Path(temp)/"not-present") == (node, npm)
        finally:
            try:
                if r.owned():
                    assert r.stop().get("ok")
                    if r._active_proc:
                        r._active_proc.wait(timeout=5)
            finally:
                os.environ.clear()
                os.environ.update(original)
        # A separate data directory simulates a user who already has a verified
        # system runtime. Reuse it without extracting a second bundled copy.
        existing=find_system_runtime([node])
        assert existing and existing[0].resolve()==node.resolve()
        reused=ManagedRuntime(Path(temp)/"existing-user-data")
        reused.external=lambda: []
        reused._system_runtime=lambda: existing
        reused._client_entry=lambda version: base/"dist"/"index.js"
        try:
            assert reused.start(proxy="http://127.0.0.1:1").get("started")
            deadline=time.monotonic()+8
            while time.monotonic()<deadline and not reused.ready("fixture-device"):
                time.sleep(.05)
            assert reused.ready("fixture-device")
            assert reused.owned() and Path(reused.owned().exe()).resolve()==node.resolve()
            assert not (reused.root/"node-runtime").exists()
        finally:
            if reused.owned():
                assert reused.stop().get("ok")
                if reused._active_proc:
                    reused._active_proc.wait(timeout=5)
        return {"bundled_node": node_version, "bundled_npm": npm_version,
                "bundled_runtime_smoke": True, "existing_runtime_reuse_smoke": True}
