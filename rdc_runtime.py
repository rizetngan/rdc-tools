"""Managed-agent lifecycle. An externally started official CLI is never terminated."""
from __future__ import annotations
import json
import os
import re
import shutil
import sys
import rdc_node
import subprocess
import time
import uuid
import threading
from datetime import datetime, timezone
from rdc_runtime_status import LogHealth, LogClock
from pathlib import Path

import psutil


DEFAULT_AGENT_VERSION = "0.3.9"
PACKAGE = "@wonderwhy-er/desktop-commander"

# First install runs as a supervised process; an ordinary subsequent launch
# runs the installed official CLI directly, without npm or a registry request.
# A stage is never promoted until its exact package version/entry point exist.
BOOTSTRAP = r"""
const fs=require('node:fs'), path=require('node:path'), cp=require('node:child_process');
const [npmCli, root, version]=process.argv.slice(1);
const packageName='@wonderwhy-er/desktop-commander';
const versionDir=path.join(root,version);
const entry=base=>path.join(base,'node_modules',packageName,'dist','index.js');
const verified=base=>{try{const p=JSON.parse(fs.readFileSync(path.join(base,'node_modules',packageName,'package.json'),'utf8'));return p.name===packageName&&p.version===version&&p.bin['desktop-commander']==='dist/index.js'&&fs.statSync(entry(base)).isFile()}catch(_){return false}};
let child;
function done(code){const n=Number.isInteger(code)?code:1;console.log('[RDC Tools] client exit '+n);process.exit(n)}
function launch(){
  console.log('[RDC Tools] launching official client');
  child=cp.spawn(process.execPath,[entry(versionDir),'remote'],{stdio:'inherit',windowsHide:true});
  child.once('error',()=>done(1));child.once('exit',done);
}
if(verified(versionDir))launch();
else {
  console.log('[RDC Tools] preparing official client');
  fs.mkdirSync(root,{recursive:true});
  // A cold install must revalidate metadata. --prefer-offline accepted an
  // obsolete cached packument on a real Mac and produced ETARGET for 0.3.9.
  // Keep the exact version and never clear the user's global npm cache.
  function clean(dir){if(dir)try{fs.rmSync(dir,{recursive:true,force:true})}catch(_){}}
  function install(retry){
    const stage=fs.mkdtempSync(path.join(root,'.staging-'));
    const freshCache=retry?fs.mkdtempSync(path.join(root,'.npm-retry-cache-')):null;
    const args=[npmCli,'install','--prefix',stage,'--save-exact','--no-audit','--no-fund',
      '--prefer-online','--fetch-retries=2','--fetch-retry-mintimeout=1000','--fetch-retry-maxtimeout=5000',
      '--fetch-timeout=30000',...(freshCache?['--cache',freshCache]:[]),packageName+'@'+version];
    let stderrTail='';
    child=cp.spawn(process.execPath,args,{stdio:['ignore','inherit','pipe'],windowsHide:true});
    child.stderr.on('data',buf=>{
      process.stderr.write(buf);
      stderrTail=(stderrTail+buf.toString()).slice(-16384);
    });
    child.once('error',()=>{clean(stage);clean(freshCache);done(1)});
    child.once('close',code=>{
      clean(freshCache);
      if(code!==0||!verified(stage)){
        clean(stage);
        if(!retry && /\bETARGET\b/i.test(stderrTail)){
          console.log('[RDC Tools] refreshing package metadata with an isolated cache');
          return install(true);
        }
        return done(code||1);
      }
      try {
        if(fs.existsSync(versionDir)){if(!verified(versionDir))fs.renameSync(versionDir,versionDir+'.invalid-'+Date.now());}
        if(!verified(versionDir))fs.renameSync(stage,versionDir);
        else clean(stage);
        if(!verified(versionDir))return done(1);
        launch();
      }catch(_){clean(stage);done(1)}
    });
  }
  install(false);
}
"""
class ManagedRuntime:
    def __init__(self, directory: Path):
        self.root = directory
        self.record = directory / "managed-process.json"
        self.log = directory / "managed-remote.log"
        self.client_root = directory / "official-client"
        self._health_lock = threading.RLock()
        self._log_key = None
        self._log_offset = 0
        self._log_pending = b""
        self._health = LogHealth()
        self._clock = None
        self._active_proc = None

    @staticmethod
    def _verified_entry(base, version):
        try:
            meta = json.loads((base / "package.json").read_text(encoding="utf-8"))
            entry = base / "dist" / "index.js"
            if (meta.get("name") == PACKAGE and meta.get("version") == version and
                    meta.get("bin", {}).get("desktop-commander") == "dist/index.js" and entry.is_file()):
                return entry
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        return None

    def _client_entry(self, version):
        suffix = Path("node_modules") / "@wonderwhy-er" / "desktop-commander"
        entry = self._verified_entry(self.client_root / version / suffix, version)
        if entry:
            return entry
        # Existing installations made by the old npx-based launcher are not
        # redownloaded. Only exact local package identity is accepted, and
        # there is no network request or lifecycle script for this path.
        if os.name == "nt":
            cache = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "npm-cache"
        else:
            cache = Path.home() / ".npm"
        cache = Path(os.environ.get("npm_config_cache") or os.environ.get("NPM_CONFIG_CACHE") or cache)
        try:
            candidates = (cache / "_npx").iterdir()
            for n, folder in enumerate(candidates):
                if n >= 512: break
                if not folder.is_dir(): continue
                entry = self._verified_entry(folder / suffix, version)
                if entry: return entry
        except OSError:
            pass
        return None

    @staticmethod
    def _npm_cli(command, node):
        # Windows npx.cmd and UNIX symlink layouts from the Node distribution.
        candidates = (Path(command).resolve().with_name("npm-cli.js"),
                      Path(node).parent / "node_modules" / "npm" / "bin" / "npm-cli.js",
                      Path(command).parent / "node_modules" / "npm" / "bin" / "npm-cli.js")
        return next((p for p in candidates if p.is_file()), None)

    def _rotate_log(self):
        for slot in range(4, 0, -1):
            src = self.log.with_name(self.log.name + f".{slot}")
            if src.exists(): os.replace(src, self.log.with_name(self.log.name + f".{slot+1}"))
        if self.log.exists(): os.replace(self.log, self.log.with_name(self.log.name + ".1"))


    @staticmethod
    def _remote_process(p):
        try:
            args = p.cmdline()
            return any("desktop-commander" in a.lower() for a in args) and any(a == "remote" for a in args)
        except (psutil.Error, OSError):
            return False

    def owned(self):
        try:
            record = json.loads(self.record.read_text(encoding="utf-8"))
            proc = psutil.Process(record["pid"])
            if abs(proc.create_time() - record["created"]) < .01 and proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE:
                # PID + creation time identifies exactly our previously spawned parent.
                # An npm/cmd wrapper may not yet have a Node child during startup.
                return proc
        except (OSError, ValueError, KeyError, TypeError, psutil.Error):
            pass
        return None

    def external(self):
        own = self.owned()
        ignore = {own.pid} if own else set()
        if own:
            try:
                ignore.update(p.pid for p in own.children(recursive=True))
            except psutil.Error:
                pass
        result = []
        for p in psutil.process_iter(["pid"]):
            if p.pid in ignore:
                continue
            try:
                cmd = p.cmdline()
                watchdog = any(Path(x).name.casefold() in ("dc_watchdog.ps1", "dc_watchdog.sh") for x in cmd)
                # Path() on Windows and Unix follows the running platform; command
                # args can still be quoted, so match the basename after unquoting.
                watchdog = watchdog or any(x.strip('"').replace("\\", "/").rsplit("/", 1)[-1].casefold() in ("dc_watchdog.ps1", "dc_watchdog.sh") for x in cmd)
                if watchdog or self._remote_process(p):
                    result.append(p)
            except (psutil.Error, OSError):
                continue
        return result

    @staticmethod
    def _npx_and_node():
        names = ("npx.cmd", "node.exe") if os.name == "nt" else ("npx", "node")
        npx = shutil.which(names[0])
        node = shutil.which(names[1])
        if npx and node:
            return npx, node
        if os.name == "nt":
            folders = [Path(os.environ.get("ProgramFiles", "C:/Program Files"))/"nodejs"]
        else:
            folders = [Path("/opt/homebrew/bin"), Path("/usr/local/bin")]
        for folder in folders:
            a,b=folder/names[0],folder/names[1]
            if a.is_file() and b.is_file():
                return str(a),str(b)
        return None,None

    @staticmethod
    def _system_runtime():
        return rdc_node.find_system_runtime()

    def start(self, proxy="", version=None):
        if self.owned():
            return {"ok": True, "already_running": True}
        if self.external():
            return {"ok": False, "error": "检测到外部官方远程客户端。请在原终端停止，RDC Tools 不会接管或关闭它。"}
        version = DEFAULT_AGENT_VERSION if version in (None, "", "latest") else version
        if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+(?:-[\w.-]+)?", version):
            return {"ok": False, "error": "无效官方客户端版本"}
        packaged = bool(getattr(sys, "frozen", False))
        bundled = False
        npm_cli = None
        command = None
        if packaged:
            try:
                existing = self._system_runtime()
            except (OSError, ValueError, RuntimeError):
                existing = None
            if existing:
                node, npm_cli = str(existing[0]), existing[1]
            else:
                bundled = True
                try:
                    embedded_node, npm_cli = rdc_node.prepare(self.root)
                    node = str(embedded_node)
                except OSError:
                    return {"ok": False, "error": "无法准备内置远控组件，请检查磁盘空间和文件权限后重试。"}
                except (ValueError, RuntimeError):
                    return {"ok": False, "error": "内置远控组件校验失败，请重新安装 RDC Tools。"}
        else:
            # Source/developer launches retain the existing system Node path.
            command, node = self._npx_and_node()
            if not command or not node:
                return {"ok": False, "error": "源码运行需要 Node.js 22.12+；正式安装包已内置运行环境。"}
        env = os.environ.copy()
        for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy", "NO_PROXY", "no_proxy", "NODE_OPTIONS", "NODE_PATH", "NODE_USE_ENV_PROXY"):
            env.pop(key, None)
        env["PATH"] = str(Path(node).parent) + os.pathsep + env.get("PATH","")
        try:
            result = subprocess.run([node,"--version"], env=env, capture_output=True, text=True, timeout=5,
                 creationflags=0x08000000 if os.name == "nt" else 0)
            match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)(?:-.*)?", result.stdout.strip())
            if not match:
                raise ValueError("unknown Node version")
            version_tuple = tuple(map(int,match.groups()))
            if bundled and result.stdout.strip() != "v" + rdc_node.NODE_VERSION:
                return {"ok":False,"error":"内置远控组件版本异常，请重新安装 RDC Tools。"}
            if version_tuple < (22,12,0):
                return {"ok":False,"error":"官方客户端需要 Node.js 22.12 或更高版本"}
            if proxy and not (version_tuple[0] == 22 and version_tuple >= (22,21,0) or version_tuple >= (24,5,0)):
                return {"ok":False,"error":"配置代理时需要 Node.js 22.21+（22 LTS）或 24.5+，请更新 Node.js"}
        except (subprocess.SubprocessError,OSError,ValueError):
            return {"ok":False,"error":"内置远控组件无法启动，请重新安装 RDC Tools。" if bundled else "无法确认 Node.js 版本"}
        if proxy:
            env.update(HTTP_PROXY=proxy, HTTPS_PROXY=proxy, NODE_USE_ENV_PROXY="1")
        self.root.mkdir(parents=True, exist_ok=True)
        entry = self._client_entry(version)
        cold = entry is None
        if entry is not None:
            args = [node, str(entry), "remote"]
        else:
            if not packaged:
                npm_cli = self._npm_cli(command, node)
            if not npm_cli:
                return {"ok": False, "error": "内置远控组件缺失，请重新安装 RDC Tools。" if packaged else "未找到 Node.js 的 npm 安装组件，请修复 Node.js 安装。"}
            # No script is run in the active official-client directory while
            # an agent is connected. This helper is spawned only on cold start.
            args = [node, "-e", BOOTSTRAP, str(npm_cli), str(self.client_root), version]
        try:
            self._rotate_log()
            with self.log.open("wb") as stream:
                if not cold:
                    stream.write(b"[RDC Tools] launching official client\n")
                    stream.flush()
                proc = subprocess.Popen(args, cwd=str(self.root), env=env, stdout=stream, stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL, start_new_session=os.name != "nt",
                    creationflags=0x08000000 if os.name == "nt" else 0)
            ps = psutil.Process(proc.pid)
            tmp = self.record.with_suffix(".tmp")
            tmp.write_text(json.dumps({"pid": proc.pid, "created": ps.create_time(),
                                      "generation": uuid.uuid4().hex, "version": version, "cold": cold}), encoding="utf-8")
            os.replace(tmp, self.record)
            self._active_proc = proc
            return {"ok": True, "started": True, "cold": cold}
        except (OSError, psutil.Error) as exc:
            # Only this attempt's child can be cleaned up if recording ownership
            # failed; never act on a discovered external client.
            if "proc" in locals():
                try:
                    children = psutil.Process(proc.pid).children(recursive=True)
                    proc.terminate()
                    for child in reversed(children):
                        try: child.terminate()
                        except psutil.Error: pass
                except (OSError, psutil.Error): pass
            return {"ok": False, "error": f"无法启动官方客户端：{type(exc).__name__}"}

    def stop(self):
        proc = self.owned()
        if not proc:
            if self.external():
                return {"ok": False, "error": "外部官方客户端不在本工具的管理范围，未停止它。"}
            return {"ok": True, "stopped": 0}
        try:
            targets = proc.children(recursive=True) + [proc]
            for item in reversed(targets):
                try:
                    item.terminate()
                except psutil.NoSuchProcess:
                    pass
            _, alive = psutil.wait_procs(targets, timeout=5)
            for item in alive:
                try:
                    item.kill()
                except psutil.NoSuchProcess:
                    pass
            _, alive = psutil.wait_procs(alive, timeout=3)
            if alive:
                return {"ok": False, "error": "托管客户端未完全停止。"}
            self.record.unlink(missing_ok=True)
            return {"ok": True, "stopped": len(targets)}
        except psutil.Error as exc:
            return {"ok": False, "error": f"停止托管客户端失败：{exc}"}

    def tail(self, limit=100):
        try:
            with self.log.open("rb") as f:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - 256 * 1024))
                return f.read().decode("utf-8", "replace").splitlines()[-limit:]
        except OSError:
            return []

    def health(self, device_id):
        """Incrementally reduce the current process's exact readiness events."""
        with self._health_lock:
            own = self.owned()
            if not own:
                exit_code = self._active_proc.poll() if self._active_proc else None
                return {"phase": "failed" if exit_code not in (None, 0) else "stopped",
                        "ready": False, "exit_code": exit_code}
            try:
                rec = json.loads(self.record.read_text(encoding="utf-8"))
                key = (rec.get("pid"), rec.get("created"), rec.get("generation"))
            except (OSError, ValueError, TypeError):
                key = ("test-or-legacy", own.pid)
            backlog = False
            try:
                with self.log.open("rb") as f:
                    st = os.fstat(f.fileno())
                    key = (key, st.st_ino)
                    if key != self._log_key or st.st_size < self._log_offset:
                        self._health = LogHealth()
                        try:
                            created = float(own.create_time())
                            if not 946684800 <= created <= time.time() + 10: created = st.st_mtime
                        except (psutil.Error, TypeError, ValueError): created = st.st_mtime
                        self._clock = LogClock(created)
                        self._log_offset = 0
                        self._log_pending = b""
                        self._log_key = key
                    f.seek(self._log_offset)
                    # No last-N-lines readiness loss; consume output from this
                    # generation in bounded chunks and hold incomplete lines.
                    raw = f.read(1024 * 1024)
                    self._log_offset = f.tell()
                    backlog = self._log_offset < st.st_size
                    lines = (self._log_pending + raw).split(b"\n")
                    self._log_pending = lines.pop()[-16384:]
                    stamp = datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(timespec="milliseconds")
                    for line in lines:
                        decoded = line.decode("utf-8", "replace")
                        self._health.feed(decoded, self._clock.stamp(decoded, stamp) if self._clock else stamp)
            except OSError:
                pass
            result = self._health.snapshot(device_id)
            if backlog:
                result.update(phase="starting", ready=False)
            # Process tree is not inferred from cmd wrapper presence: once a
            # direct Node CLI starts it remains the recorded, verified owner.
            # For the cold bootstrap, it owns the child until it exits.
            return result

    def ready(self, device_id):
        return bool(self.health(device_id).get("ready"))
