"""Build a native directory/app bundle and release archive on its target platform."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import time
import sys
import zipfile
import tarfile
import base64

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "release"
DIST = ROOT / "dist"
NAME = "RDC Tools"


def zip_tree(src: Path, dest: Path):
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(src.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(src))


def sha256_file(path: Path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    path.with_suffix(path.suffix + ".sha256").write_text(
        f"{digest.hexdigest()}  {path.name}\n", encoding="utf-8"
    )


def smoke_test(executable: Path, version: str):
    report = ROOT / "build" / "entrypoint-smoke.json"
    report.unlink(missing_ok=True)
    subprocess.run([str(executable), "--smoke-test", str(report)], check=True, timeout=60)
    result = json.loads(report.read_text(encoding="utf-8"))
    if not result.get("ok") or result.get("entrypoint") != "rdc_gui.pyw" or result.get("version") != version:
        raise RuntimeError("Packaged entrypoint smoke test failed")
    if not result.get("update_tls_roots"):
        raise RuntimeError("Packaged updater TLS trust store missing")
    if result.get("brand_icon") != "rdc-icon":
        raise RuntimeError("Packaged brand icon missing")
    if result.get("helper_version") != "0.3.1":
        raise RuntimeError("Bundled browser helper missing or wrong version")
    if platform.system() in ("Windows","Darwin") and result.get("update_worker") is not True:
        raise RuntimeError("Packaged update worker missing")
    if platform.system() == "Windows" and (result.get("native_reader") is not True or result.get("native_flow") is not True):
        raise RuntimeError("Packaged UIA native reader missing")
    if platform.system() == "Darwin" and result.get("native_flow") is not True:
        raise RuntimeError("Packaged macOS native accessibility reader missing")
    if platform.system() == "Windows" and result.get("vault_smoke") != "DPAPI synthetic roundtrip":
        raise RuntimeError("Packaged DPAPI smoke test missing")
    sys.path.insert(0, str(ROOT))
    from rdc_node import NODE_VERSION
    if result.get("bundled_node") != "v" + NODE_VERSION or result.get("bundled_runtime_smoke") is not True or result.get("existing_runtime_reuse_smoke") is not True:
        raise RuntimeError("Packaged Node/npm or isolated managed launch smoke failed")
    print("Packaged entrypoint smoke test:", result)


def build_native_reader():
    """Compile the small Windows UIA helper on the native build host."""
    windir = Path(os.environ["WINDIR"])
    csc = windir / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe"
    refs = []
    for name in ("UIAutomationClient", "UIAutomationTypes", "WindowsBase"):
        candidates = sorted((windir / "Microsoft.NET" / "assembly" / "GAC_MSIL" / name).rglob(name + ".dll"))
        if not candidates:
            raise RuntimeError("Windows UIA reference missing: " + name)
        refs.append("/reference:" + str(candidates[0]))
    src = ROOT / "native-import" / "ReadRdc.cs"
    exe = ROOT / "build" / "native-import" / "ReadRdc.exe"
    exe.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(csc), "/nologo", "/target:exe", "/platform:anycpu", "/optimize+",
                    "/codepage:65001", "/win32icon:"+str(ROOT/"web/assets/rdc-icon.ico"), "/out:" + str(exe), *refs, str(src)], check=True, timeout=60)
    probe = subprocess.run([str(exe), "--self-test"], capture_output=True, check=True, timeout=15)
    if not json.loads(probe.stdout.decode("utf-8-sig")).get("ok"):
        raise RuntimeError("Native UIA reader self-test failed")
    overlay=exe.parent/"ReaderOverlay.exe"
    subprocess.run([str(csc), "/nologo", "/target:exe", "/platform:anycpu", "/optimize+",
                    "/codepage:65001", "/win32icon:"+str(ROOT/"web/assets/rdc-icon.ico"), "/out:"+str(overlay),str(ROOT/"native-import"/"ReaderOverlay.cs")],
                   check=True,timeout=60)
    updater=exe.parent/"UpdateWorker.exe"
    subprocess.run([str(csc), "/nologo", "/target:winexe", "/platform:anycpu", "/optimize+",
                    "/codepage:65001", "/win32icon:"+str(ROOT/"web/assets/rdc-icon.ico"),
                    "/reference:System.Web.Extensions.dll","/reference:System.Windows.Forms.dll",
                    "/out:"+str(updater),str(ROOT/"native-import"/"UpdateWorker.cs")],check=True,timeout=60)
    subprocess.run([str(updater),"--self-test"],check=True,timeout=30)
    flow=exe.parent/"ReadGptFlow.exe"
    flow_overlay=exe.parent/"GptFlowOverlay.exe"
    subprocess.run([str(csc),"/nologo","/target:exe","/platform:anycpu","/optimize+","/codepage:65001","/out:"+str(flow),*refs,str(ROOT/"native-import"/"ReadGptFlow.cs")],check=True,timeout=60)
    subprocess.run([str(csc),"/nologo","/target:exe","/platform:anycpu","/optimize+","/codepage:65001","/out:"+str(flow_overlay),str(ROOT/"native-import"/"GptFlowOverlay.cs")],check=True,timeout=60)
    return exe, overlay, updater, flow, flow_overlay


def build(version: str):
    system = platform.system()
    if system not in ("Windows", "Darwin"):
        raise SystemExit("Native release builds require Windows or macOS")
    os.chdir(ROOT)
    version_file = ROOT / "build" / "metadata" / "version.txt"
    version_file.parent.mkdir(parents=True, exist_ok=True)
    version_file.write_text(version, encoding="utf-8")
    command = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
        "--onedir", "--name", NAME, "--paths", str(ROOT), "--add-data",
        f"{ROOT / 'web'}{os.pathsep}web", "--add-data", f"{ROOT / 'browser-import'}{os.pathsep}browser-import", "--add-data", f"{version_file}{os.pathsep}.", "--collect-submodules", "webview",
        "--collect-submodules", "pystray", "--collect-data", "webview",
        "--collect-submodules", "mcp.client", "--collect-submodules", "mcp.shared",
        "--collect-data", "mcp", "--exclude-module", "mcp.cli",
        "--collect-all", "keyring", "--copy-metadata", "keyring",
        "--copy-metadata", "mcp", "--distpath", str(DIST),
        "--workpath", str(ROOT / "build"), "--specpath", str(ROOT / "build"),
    ]
    if system == "Windows":
        reader, overlay, updater, flow, flow_overlay = build_native_reader()
        command += ["--icon", str(ROOT/"web/assets/rdc-icon.ico"), "--add-data", f"{reader}{os.pathsep}native-import", "--add-data", f"{overlay}{os.pathsep}native-import", "--add-data", f"{updater}{os.pathsep}native-import", "--add-data", f"{flow}{os.pathsep}native-import", "--add-data", f"{flow_overlay}{os.pathsep}native-import"]
    if system == "Darwin":
        command += ["--icon", str(ROOT/"web/assets/rdc-icon.icns"), "--osx-bundle-identifier", "com.rizetngan.rdc-tools", "--hidden-import", "ApplicationServices", "--hidden-import", "HIServices", "--hidden-import", "Quartz"]
    command.append(str(ROOT / "rdc_gui.pyw"))
    subprocess.run(command, check=True)
    # Console host uses stdio native messaging; independent from the windowed GUI.
    bridge_name = "RDC GPT Bridge"
    bridge_dist = ROOT / "build" / "bridge-dist"
    (ROOT / "build" / "bridge").mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                    "--console", "--onefile", "--name", bridge_name, "--paths", str(ROOT),
                    *(["--icon",str(ROOT/"web/assets/rdc-icon.ico")] if system=="Windows" else []),
                    "--distpath", str(bridge_dist), "--workpath", str(ROOT / "build" / "bridge"),
                    "--specpath", str(ROOT / "build" / "bridge"), str(ROOT / "rdc_gpt_bridge.py")], check=True)
    bridge_binary = bridge_dist / (bridge_name + (".exe" if system == "Windows" else ""))
    subprocess.run([str(bridge_binary), "--self-test"], check=True, timeout=60)
    OUTPUT.mkdir(exist_ok=True)
    arch = {"AMD64": "x64", "x86_64": "x64", "arm64": "arm64"}.get(platform.machine(), platform.machine())
    sys.path.insert(0, str(ROOT))
    from rdc_node import include_in_bundle
    if system == "Windows":
        bundle = DIST / NAME
        if not (bundle / f"{NAME}.exe").is_file():
            raise RuntimeError("Windows executable missing")
        shutil.copy2(bridge_binary, bundle / bridge_binary.name)
        include_in_bundle(bundle, ROOT / "build" / "node-downloads")
        smoke_test(bundle / f"{NAME}.exe", version)
        stage = ROOT / "build" / "windows-release"
        if stage.exists():
            shutil.rmtree(stage)
        stage.mkdir(parents=True)
        shutil.copytree(bundle, stage / "app")
        for name in ("Install.cmd", "Install.ps1", "Uninstall.cmd", "Uninstall.ps1"):
            shutil.copy2(ROOT / "packaging" / name, stage / name)
        artifact = OUTPUT / f"RDC-Tools-{version}-windows-{arch}.zip"
        zip_tree(stage, artifact)
        compiler = shutil.which("ISCC") or shutil.which("ISCC.exe")
        if compiler:
            subprocess.run([compiler, f"/DAppVersion={version}", str(ROOT / "packaging" / "windows.iss")], check=True)
            installer = OUTPUT / f"RDC-Tools-{version}-windows-x64-setup.exe"
            if not installer.is_file():
                raise RuntimeError("Native Windows installer missing")
            sha256_file(installer)
    else:
        bundle = DIST / f"{NAME}.app"
        if not (bundle / "Contents" / "MacOS" / NAME).is_file():
            raise RuntimeError("macOS executable missing")
        shutil.copy2(bridge_binary, bundle / "Contents" / "MacOS" / bridge_binary.name)
        worker_name="RDC Mac Update Worker"
        worker_dist=ROOT/"build"/"mac-update-dist"
        (ROOT/"build"/"mac-update").mkdir(parents=True,exist_ok=True)
        subprocess.run([sys.executable,"-m","PyInstaller","--noconfirm","--clean","--console",
                        "--onefile","--name",worker_name,"--paths",str(ROOT),
                        "--distpath",str(worker_dist),"--workpath",str(ROOT/"build"/"mac-update"),
                        "--specpath",str(ROOT/"build"/"mac-update"),str(ROOT/"rdc_mac_update.py")],check=True)
        worker=worker_dist/worker_name
        subprocess.run([str(worker),"--self-test"],check=True,timeout=60)
        shutil.copy2(worker,bundle/"Contents"/"MacOS"/worker_name)
        include_in_bundle(bundle / "Contents" / "Resources", ROOT / "build" / "node-downloads")
        # Restore an ad-hoc signature after adding the one-file helper. This is not notarization.
        subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(bundle)], check=True)
        smoke_test(bundle / "Contents" / "MacOS" / NAME, version)
        sys.path.insert(0,str(ROOT))
        from rdc_mac_update import package_name,make_manifest,verify_manifest,PUBLIC_KEY
        updater_package=OUTPUT/package_name(version,arch)
        with tarfile.open(updater_package,"w:gz",dereference=False) as tar:
            tar.add(bundle,arcname=bundle.name)
        manifest=make_manifest(updater_package,version,arch)
        Path(str(updater_package)+".json").write_bytes(manifest)
        # Optional maintainer-only CI secret; no signing key in source or build artifacts.
        pem=os.environ.get("RDC_UPDATE_SIGNING_KEY")
        if pem:
            from cryptography.hazmat.primitives import serialization
            private=serialization.load_pem_private_key(pem.encode("ascii"),password=None)
            sig=base64.b64encode(private.sign(manifest))
            verify_manifest(manifest,sig,version,arch,PUBLIC_KEY)
            Path(str(updater_package)+".sig").write_bytes(sig+b"\n")
        artifact = OUTPUT / f"RDC-Tools-{version}-macos-{arch}.zip"
        # ditto preserves macOS executable permissions, frameworks, bundles and attributes.
        subprocess.run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(bundle), str(artifact)], check=True)
        stage = ROOT / "build" / "macos-dmg"
        if stage.exists():
            shutil.rmtree(stage)
        stage.mkdir(parents=True)
        subprocess.run(["ditto", str(bundle), str(stage / bundle.name)], check=True)
        (stage / "Applications").symlink_to("/Applications")
        dmg = OUTPUT / f"RDC-Tools-{version}-macos-{arch}.dmg"
        command = ["hdiutil", "create", "-volname", NAME, "-srcfolder", str(stage),
                   "-ov", "-format", "UDZO", str(dmg)]
        # A hosted macOS runner may transiently hold the disk-image resource.
        # Retry only that observed transient error; every other error still fails packaging.
        for attempt in range(3):
            result = subprocess.run(command, capture_output=True, text=True)
            print(result.stdout, end="")
            print(result.stderr, end="", file=sys.stderr)
            if result.returncode == 0:
                break
            if "resource busy" not in (result.stdout + result.stderr).lower() or attempt == 2:
                result.check_returncode()
            dmg.unlink(missing_ok=True)
            time.sleep(5 * (attempt + 1))
        sha256_file(dmg)
    sha256_file(artifact)
    print(artifact)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    args = parser.parse_args()
    if not args.version.replace(".", "").replace("-", "").isalnum():
        parser.error("invalid version")
    build(args.version)
