import base64
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from rdc_mac_update import APP, make_manifest, package_name, verify_manifest, verify_payload, safe_extract, transaction
from rdc_update import BASE, select_release

class MacUpdateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.key=Ed25519PrivateKey.generate()
        self.pub=self.key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo)
    def sign(self,raw): return base64.b64encode(self.key.sign(raw))
    def test_signed_binding_and_tamper(self):
        p=self.root/package_name("2.0.2","arm64")
        p.write_bytes(b"synthetic")
        raw=make_manifest(p,"2.0.2","arm64")
        sig=self.sign(raw)
        Path(str(p)+".json").write_bytes(raw)
        Path(str(p)+".sig").write_bytes(sig)
        self.assertEqual(verify_payload(self.root,"2.0.2","arm64",self.pub),p)
        for v,a in [("2.0.1","arm64"),("2.0.2","x64")]:
            with self.assertRaises(ValueError): verify_manifest(raw,sig,v,a,self.pub)
        with self.assertRaises(ValueError):verify_manifest(raw+b" ",sig,"2.0.2","arm64",self.pub)
        with self.assertRaises(ValueError):verify_manifest(raw,sig,"2.0.2","arm64")
        p.write_bytes(b"malicious")
        with self.assertRaises(ValueError):verify_payload(self.root,"2.0.2","arm64",self.pub)
    def archive(self,member=None,target=None):
        path=self.root/"archive.tar.gz"
        with tarfile.open(path,"w:gz") as t:
            app=tarfile.TarInfo(APP);app.type=tarfile.DIRTYPE;t.addfile(app)
            file=tarfile.TarInfo(APP+"/ok");file.size=2;t.addfile(file,io.BytesIO(b"ok"))
            if member:
                info=tarfile.TarInfo(member)
                if target is not None:info.type=tarfile.SYMTYPE;info.linkname=target;t.addfile(info)
                else:info.size=1;t.addfile(info,io.BytesIO(b"x"))
        return path
    def test_archive_preflight(self):
        for i,(path,target) in enumerate([("../outside",None),(APP+"/bad","../../outside"),(APP+"/bad","/etc/passwd"),(APP+"/OK",None),(APP+"/a/../../escape",None)]):
            dst=self.root/str(i);dst.mkdir()
            with self.assertRaises(ValueError):safe_extract(self.archive(path,target),dst)
            self.assertEqual(list(dst.iterdir()),[])
        dst=self.root/"valid";dst.mkdir()
        self.assertEqual((safe_extract(self.archive(APP+"/link","ok"),dst)/"link").read_bytes(),b"ok")
    def test_transaction_rollback_and_success(self):
        app=self.root/"app";app.mkdir();(app/"old").write_text("old")
        incoming=self.root/"incoming";incoming.mkdir();(incoming/"new").write_text("new")
        backup=self.root/"backup"
        with self.assertRaises(RuntimeError):transaction(app,incoming,backup,self.root,"2.0.2",launcher=lambda *a:False)
        self.assertTrue((app/"old").is_file());self.assertFalse(backup.exists());self.assertTrue((incoming/"new").is_file())
        transaction(app,incoming,backup,self.root,"2.0.2",launcher=lambda *a:True)
        self.assertTrue((app/"new").is_file());self.assertTrue((backup/"old").is_file())
    def test_release_requires_signed_mac_assets(self):
        tag="v2.0.2";name="RDC-Tools-2.0.2-macos-arm64.dmg";pack=package_name("2.0.2","arm64")
        def release(extra):
            return {"tag_name":tag,"draft":False,"prerelease":False,"assets":[{"name":n,"browser_download_url":BASE+"/download/"+tag+"/"+n} for n in [name,name+".sha256",*extra]]}
        self.assertFalse(select_release([release([pack,pack+".json"])],"2.0.1","Darwin","arm64")["signed_update"])
        self.assertTrue(select_release([release([pack,pack+".json",pack+".sig"])],"2.0.1","Darwin","arm64")["signed_update"])
        self.assertFalse(select_release([release([pack,pack+".json",pack+".sig"])],"2.0.1","Darwin","x86_64").get("signed_update",False))
