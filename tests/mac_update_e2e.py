"""Disposable runner: exercise real packaged macOS app + synthetic signing key."""
import base64, hashlib, os, shutil, sys, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from rdc_mac_update import APP,arch_name,package_name,verify_payload,safe_extract,smoke,transaction,restart

if os.environ.get("GITHUB_ACTIONS")!="true" or sys.platform!="darwin":
    raise SystemExit("Disposable macOS runner only")
version=os.environ["VERSION"]
arch=arch_name()
name=package_name(version,arch)
with tempfile.TemporaryDirectory(prefix="rdc-mac-update-",dir=os.environ["RUNNER_TEMP"]) as directory:
    root=Path(directory).resolve()
    data=root/"userdata";data.mkdir()
    (data/"config.json").write_text('{"import_legacy_done":true,"desired_running":false,"autostart_agent":false}')
    os.environ["RDC_TOOLS_DATA_DIR"]=str(data)
    record=data/"synthetic-user-data.txt";record.write_bytes(b"preserve")
    updates=data/"updates";updates.mkdir()
    stage=updates/"update-fixture";stage.mkdir()
    for n in (name,name+".json"):shutil.copy2(Path("release")/n,stage/n)
    key=Ed25519PrivateKey.generate()
    pub=key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo)
    raw=(stage/(name+".json")).read_bytes()
    (stage/(name+".sig")).write_bytes(base64.b64encode(key.sign(raw)))
    package=verify_payload(stage,version,arch,pub)
    incoming_parent=root/"incoming";incoming_parent.mkdir()
    incoming=safe_extract(package,incoming_parent)
    smoke(incoming,version,stage)
    installed=root/APP;installed.mkdir();(installed/"old-marker").write_text("old")
    backup=root/"rollback"
    try:
        transaction(installed,incoming,backup,stage,version,launcher=lambda *a:False)
        raise AssertionError("expected rollback")
    except RuntimeError:
        assert (installed/"old-marker").is_file() and not backup.exists()
    # Real on-disk replacement plus native launch, front-end get_config acknowledgement.
    transaction(installed,incoming,backup,stage,version)
    assert (backup/"old-marker").is_file() and record.read_bytes()==b"preserve"
    assert (stage/"restart-ready").read_text("utf-8")==version
    print("PASS signed payload, extracted native bundle, strict codesign, native smoke, rollback, replacement, real frontend restart, preserved user data")
    # Stop only exact test-bundle process.
    import psutil
    exe=str(installed/"Contents"/"MacOS"/"RDC Tools")
    for proc in psutil.process_iter(["exe"]):
        try:
            if proc.info["exe"]==exe:proc.terminate();proc.wait(timeout=10)
        except (psutil.NoSuchProcess,psutil.AccessDenied):pass
