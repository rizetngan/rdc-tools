"""QA only: exercise the shipped worker with the project's real signed release payload."""
import os, plistlib, shutil, subprocess, sys, tempfile, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rdc_mac_update import APP,IDENTIFIER,arch_name,package_name,verify_payload,safe_extract,wait_until

if sys.platform!="darwin" or os.environ.get("GITHUB_ACTIONS")!="true":
    raise SystemExit("Disposable macOS CI only")
version=os.environ["VERSION"]
arch=arch_name()
name=package_name(version,arch)
with tempfile.TemporaryDirectory(prefix="rdc-real-worker-",dir=os.environ["RUNNER_TEMP"]) as d:
    root=Path(d).resolve()
    data=root/"userdata";data.mkdir()
    (data/"config.json").write_text('{"import_legacy_done":true,"desired_running":false}')
    tokenless=data/"preserve.txt";tokenless.write_bytes(b"synthetic user data")
    os.environ["RDC_TOOLS_DATA_DIR"]=str(data)
    updates=data/"updates";updates.mkdir()
    stage=updates/"update-real-worker";stage.mkdir()
    for n in (name,name+".json",name+".sig"):
        shutil.copy2(Path("staged-artifact")/n,stage/n)
    package=verify_payload(stage,version,arch)
    extraction=root/"worker-copy";extraction.mkdir()
    incoming=safe_extract(package,extraction)
    helper=stage/"RDC Mac Update Worker"
    shutil.copy2(incoming/"Contents"/"MacOS"/helper.name,helper)
    subprocess.run([str(helper),"--self-test"],check=True,timeout=60)
    installed=root/APP
    binary=installed/"Contents"/"MacOS"/"RDC Tools"
    binary.parent.mkdir(parents=True)
    with (installed/"Contents"/"Info.plist").open("wb") as f:
        plistlib.dump({"CFBundleIdentifier":IDENTIFIER,"CFBundleExecutable":"RDC Tools"},f)
    (installed/"old-marker").write_text("old")
    c=root/"old.c";c.write_text("#include <unistd.h>\nint main(void){for(;;)sleep(1);return 0;}\n")
    subprocess.run(["/usr/bin/clang",str(c),"-o",str(binary)],check=True)
    old=subprocess.Popen([str(binary)],start_new_session=True)
    log=stage/"worker-ci.log"
    with log.open("wb") as out:
        helper_proc=subprocess.Popen([str(helper),"--apply",str(installed),str(stage),str(old.pid),version],stdout=out,stderr=out)
    try:
        if not wait_until(lambda:(stage/"worker-ready").is_file() or helper_proc.poll() is not None,180):
            raise RuntimeError("Worker preflight timed out")
        if not (stage/"worker-ready").is_file():
            raise RuntimeError("Worker did not acknowledge verified payload")
        (stage/"worker-commit").write_text("commit")
        old.terminate();old.wait(timeout=10)
        if helper_proc.wait(timeout=130)!=0:
            raise RuntimeError("Packaged worker failed")
        assert (stage/"result.txt").read_text()=="success"
        assert (stage/"restart-ready").read_text()==version
        backups=list(root.glob(".RDC Tools.rollback-*"))
        assert len(backups)==1 and (backups[0]/"old-marker").is_file()
        assert tokenless.read_bytes()==b"synthetic user data"
        print("PASS: project signature, real shipped worker, old PID identity, handoff, same-filesystem replacement, real frontend restart and preserved account directory")
    finally:
        if old.poll() is None:old.terminate();old.wait(timeout=10)
        if helper_proc.poll() is None:helper_proc.terminate();helper_proc.wait(timeout=10)
        if log.is_file():print(log.read_text(errors="replace")[-4000:])
        import psutil
        for proc in psutil.process_iter(["exe"]):
            try:
                if proc.info["exe"]==str(binary):proc.terminate();proc.wait(timeout=10)
            except (psutil.NoSuchProcess,psutil.AccessDenied):pass
