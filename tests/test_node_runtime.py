"""Private Node installation and stale npm cache regression, synthetic only."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import MagicMock, patch
from urllib.parse import unquote
import zipfile

import rdc_node
from rdc_runtime import BOOTSTRAP, DEFAULT_AGENT_VERSION, ManagedRuntime, PACKAGE


class BundleTests(unittest.TestCase):
    def test_verified_zip_cache_reuse_and_repair(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "node.zip"
            with zipfile.ZipFile(archive, "w") as z:
                for name, content in (("node.exe", "fixture"), ("node_modules/npm/bin/npm-cli.js", "fixture npm"), ("LICENSE", "fixture license")):
                    z.writestr("node-fixture/" + name, content)
            spec = rdc_node.Distribution("node-fixture", "node.zip", rdc_node.digest(archive),
                                         "node.exe", "node_modules/npm/bin/npm-cli.js")
            data = root / "data"
            first = rdc_node.prepare(data, archive, spec)
            self.assertEqual(first, rdc_node.prepare(data, root / "missing.zip", spec))
            self.assertEqual(first[0].read_text(), "fixture")
            self.assertTrue(first[0].is_relative_to(data))
            # Corruption creates a fresh directory without deleting the prior one,
            # which could contain a running process.
            first[0].write_text("corrupt")
            repaired = rdc_node.prepare(data, archive, spec)
            self.assertNotEqual(first[0], repaired[0])
            self.assertTrue(first[0].exists())
            self.assertEqual(repaired[0].read_text(), "fixture")
            self.assertEqual(repaired, rdc_node.prepare(data, archive, spec))

    def test_hash_and_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "node.zip"
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("node-fixture/../../escape.txt", "unsafe")
            spec = rdc_node.Distribution("node-fixture", "node.zip", "0"*64, "node.exe", "npm.js")
            with self.assertRaises(ValueError):
                rdc_node.prepare(root/"data", archive, spec)
            spec = rdc_node.Distribution("node-fixture", "node.zip", rdc_node.digest(archive), "node.exe", "npm.js")
            with self.assertRaises(ValueError):
                rdc_node.prepare(root/"data", archive, spec)
            self.assertFalse((root/"escape.txt").exists())

    def test_tar_preserves_safe_npm_links_and_executable(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root/"node.tar.gz"
            with tarfile.open(archive, "w:gz") as t:
                for name, content, mode in (
                        ("bin/node", b"fixture binary", 0o755),
                        ("lib/node_modules/npm/bin/npm-cli.js", b"fixture npm", 0o644),
                        ("LICENSE", b"fixture license", 0o644)):
                    info = tarfile.TarInfo("node-fixture/"+name)
                    info.size = len(content); info.mode=mode
                    t.addfile(info, io.BytesIO(content))
                link=tarfile.TarInfo("node-fixture/bin/npm")
                link.type=tarfile.SYMTYPE
                link.linkname="../lib/node_modules/npm/bin/npm-cli.js"
                t.addfile(link)
            spec = rdc_node.Distribution("node-fixture", "node.tar.gz", rdc_node.digest(archive),
                                         "bin/node", "lib/node_modules/npm/bin/npm-cli.js")
            # Windows symlink creation requires OS-specific permission; its real package is ZIP.
            if os.name=="nt":
                self.skipTest("macOS/Unix tar symlink layout")
            node,npm=rdc_node.prepare(root/"data",archive,spec)
            self.assertTrue(os.access(node,os.X_OK))
            self.assertEqual((node.parent/"npm").resolve(),npm.resolve())

    def test_frozen_cold_start_uses_private_node_and_npm(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);r=ManagedRuntime(root)
            r.owned=lambda:None;r.external=lambda:[]
            node=root/"node-runtime"/"node";npm=root/"node-runtime"/"npm-cli.js"
            with patch.object(sys,"frozen",True,create=True), patch.object(r,"_system_runtime",return_value=None), patch("rdc_runtime.rdc_node.prepare",return_value=(node,npm)) as prepare, patch.object(r,"_npx_and_node",side_effect=AssertionError("system lookup")), patch.object(r,"_client_entry",return_value=None), patch("rdc_runtime.subprocess.run",return_value=MagicMock(stdout="v"+rdc_node.NODE_VERSION)), patch("rdc_runtime.subprocess.Popen",return_value=MagicMock(pid=123)) as popen, patch("rdc_runtime.psutil.Process",return_value=MagicMock(create_time=lambda:1)):
                out=r.start(proxy="http://127.0.0.1:1234")
                self.assertTrue(out["ok"])
                self.assertTrue(out["cold"])
                prepare.assert_called_once_with(root)
                args=popen.call_args.args[0]
                self.assertEqual(args[0],str(node))
                self.assertEqual(args[3],str(npm))
                self.assertEqual(args[-1],DEFAULT_AGENT_VERSION)
                self.assertEqual(popen.call_args.kwargs["env"]["NODE_USE_ENV_PROXY"],"1")

    def test_compatible_system_node_skips_bundled_extraction(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);r=ManagedRuntime(root)
            r.owned=lambda:None;r.external=lambda:[]
            node=root/"existing"/"node";npm=root/"existing"/"npm-cli.js"
            with patch.object(sys,"frozen",True,create=True), patch.object(r,"_system_runtime",return_value=(node,npm)), patch("rdc_runtime.rdc_node.prepare",side_effect=AssertionError("should skip extraction")) as prepare, patch.object(r,"_client_entry",return_value=None), patch("rdc_runtime.subprocess.run",return_value=MagicMock(stdout="v24.24.0")), patch("rdc_runtime.subprocess.Popen",return_value=MagicMock(pid=123)) as popen, patch("rdc_runtime.psutil.Process",return_value=MagicMock(create_time=lambda:1)):
                self.assertTrue(r.start(proxy="http://127.0.0.1:1234")["ok"])
                prepare.assert_not_called()
                args=popen.call_args.args[0]
                self.assertEqual(args[0],str(node))
                self.assertEqual(args[3],str(npm))
                self.assertFalse((root/"node-runtime").exists())

    def test_system_identity_requires_patched_lts_and_native_arch(self):
        system="win32" if os.name=="nt" else "darwin"
        spec=rdc_node.distribution("Windows" if os.name=="nt" else "Darwin","x64")
        with patch.object(rdc_node,"distribution",return_value=spec):
            def acceptable(v,arch="x64",lts="Jod"):
                return rdc_node._compatible_identity({"version":v,"arch":arch,"platform":system,"lts":lts})
            self.assertTrue(acceptable("v22.24.0"))
            self.assertTrue(acceptable("v24.24.0",lts="Krypton"))
            self.assertFalse(acceptable("v22.21.0"))
            self.assertFalse(acceptable("v22.24.0",arch="arm64"))
            self.assertFalse(acceptable("v23.1.0",lts=""))
            self.assertFalse(acceptable("v24.24.0-rc.1"))

    def test_incomplete_system_install_is_skipped(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);node=root/"node";node.write_text("fixture")
            spec=rdc_node.distribution("Windows" if os.name=="nt" else "Darwin","x64")
            result=MagicMock(stdout=json.dumps({"version":"v24.24.0","arch":"x64","platform":"win32" if os.name=="nt" else "darwin","lts":"Krypton"}))
            with patch.object(rdc_node,"distribution",return_value=spec), patch("rdc_node.subprocess.run",return_value=result):
                self.assertIsNone(rdc_node.find_system_runtime([node]))


def system_node():
    node=shutil.which("node")
    npx=shutil.which("npx.cmd" if os.name=="nt" else "npx")
    npm=ManagedRuntime._npm_cli(npx,node) if node and npx else None
    return node,npm


class BootstrapTests(unittest.TestCase):
    def test_etarget_retries_once_with_fresh_cache_and_reuses_exact_version(self):
        node,_=system_node()
        if not node:self.skipTest("Node not installed in development test environment")
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            fixture=root/"npm-fixture.js"
            fixture.write_text(r"""
const fs=require('node:fs'),path=require('node:path');
const a=process.argv.slice(2),stage=a[a.indexOf('--prefix')+1],retry=a.includes('--cache');
if(!a.includes('--prefer-online')||a.includes('--prefer-offline')||!a.includes('@wonderwhy-er/desktop-commander@0.3.9'))process.exit(3);
if(!retry){console.error('npm error code ETARGET');process.exit(1)}
const cache=a[a.indexOf('--cache')+1];
if(!path.basename(cache).startsWith('.npm-retry-cache-'))process.exit(4);
const base=path.join(stage,'node_modules','@wonderwhy-er','desktop-commander');
fs.mkdirSync(path.join(base,'dist'),{recursive:true});
fs.writeFileSync(path.join(base,'package.json'),JSON.stringify({name:'@wonderwhy-er/desktop-commander',version:'0.3.9',bin:{'desktop-commander':'dist/index.js'}}));
fs.writeFileSync(path.join(base,'dist','index.js'),'console.log("SYNTHETIC_REMOTE")');
""",encoding="utf-8")
            env=rdc_node.isolated_environment(root)
            result=subprocess.run([node,"-e",BOOTSTRAP,str(fixture),str(root/"client"),"0.3.9"],env=env,capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertIn("refreshing package metadata",result.stdout)
            self.assertIn("SYNTHETIC_REMOTE",result.stdout)
            self.assertEqual(sorted(x.name for x in (root/"client").iterdir()),["0.3.9"])
            fixture.unlink()
            again=subprocess.run([node,"-e",BOOTSTRAP,str(fixture),str(root/"client"),"0.3.9"],env=env,capture_output=True,text=True,timeout=15)
            self.assertEqual(again.returncode,0,again.stdout+again.stderr)
            self.assertIn("SYNTHETIC_REMOTE",again.stdout)
            self.assertNotIn("preparing official client",again.stdout)

    def test_real_npm_revalidates_stale_packument(self):
        node,npm=system_node()
        if not node or not npm:self.skipTest("Node/npm missing in development test environment")
        # No actual website or credentials. Local npm registry containing only
        # a synthetic package, first old version then exact current version.
        tarballs={}
        for v in ("0.3.8","0.3.9"):
            out=io.BytesIO()
            with tarfile.open(fileobj=out,mode="w:gz") as tar:
                for name,content in (("package.json",json.dumps({"name":PACKAGE,"version":v,"bin":{"desktop-commander":"dist/index.js"}}).encode()),("dist/index.js",b'console.log("LOCAL_REGISTRY_REMOTE")')):
                    info=tarfile.TarInfo("package/"+name);info.size=len(content);info.mode=0o644;tar.addfile(info,io.BytesIO(content))
            tarballs[v]=out.getvalue()
        state={"current":"0.3.8","metadata":0}
        class Registry(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(self):
                path=unquote(self.path)
                if path=="/"+PACKAGE:
                    state["metadata"]+=1
                    versions={}
                    for v,data in tarballs.items():
                        if v>state["current"]:continue
                        versions[v]={"name":PACKAGE,"version":v,"bin":{"desktop-commander":"dist/index.js"},
                                    "dist":{"tarball":f"http://127.0.0.1:{self.server.server_port}/{v}.tgz",
                                            "shasum":hashlib.sha1(data).hexdigest(),
                                            "integrity":"sha512-"+base64.b64encode(hashlib.sha512(data).digest()).decode()}}
                    body=json.dumps({"name":PACKAGE,"dist-tags":{"latest":state["current"]},"versions":versions}).encode()
                    kind="application/json"
                elif path.endswith(".tgz") and path[1:-4] in tarballs:
                    body=tarballs[path[1:-4]];kind="application/octet-stream"
                else:
                    self.send_error(404);return
                self.send_response(200)
                self.send_header("Content-Type",kind)
                self.send_header("Cache-Control","public, max-age=0")
                self.send_header("Content-Length",str(len(body)))
                self.end_headers();self.wfile.write(body)
        server=ThreadingHTTPServer(("127.0.0.1",0),Registry)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with tempfile.TemporaryDirectory() as temp:
                root=Path(temp);env=rdc_node.isolated_environment(root)
                env["PATH"]=str(Path(node).parent)
                env.update(npm_config_registry=f"http://127.0.0.1:{server.server_port}",
                           npm_config_globalconfig=str(root/"empty-global.npmrc"),
                           npm_config_update_notifier="false",npm_config_audit="false",npm_config_fund="false")
                def install(v,pref,directory):
                    return subprocess.run([node,str(npm),"install","--prefix",str(directory),"--no-audit","--no-fund",
                                           pref,PACKAGE+"@"+v],env=env,capture_output=True,text=True,timeout=30)
                warm=install("0.3.8","--prefer-online",root/"warm")
                self.assertEqual(warm.returncode,0,warm.stdout+warm.stderr)
                state["current"]="0.3.9"
                old=install("0.3.9","--prefer-offline",root/"old")
                # Actual npm version may have changed its cache heuristics; require
                # the managed install to make a fresh query and succeed regardless.
                before=state["metadata"]
                result=subprocess.run([node,"-e",BOOTSTRAP,str(npm),str(root/"new"),"0.3.9"],env=env,capture_output=True,text=True,timeout=40)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                self.assertIn("LOCAL_REGISTRY_REMOTE",result.stdout)
                self.assertGreaterEqual(state["metadata"],before+1)
                if old.returncode:
                    self.assertIn("ETARGET",old.stderr)
                    print("Reproduced stale npm ETARGET and verified live metadata refresh")
                else:
                    print("npm cache heuristic already refreshed; managed fresh-query test passed")
        finally:
            server.shutdown();server.server_close();thread.join(timeout=5)


if __name__=="__main__":unittest.main()
