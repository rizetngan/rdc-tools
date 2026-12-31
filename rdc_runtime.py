"""Managed-agent lifecycle. An externally started official CLI is never terminated."""
from __future__ import annotations
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import psutil


class ManagedRuntime:
    def __init__(self, directory: Path):
        self.root = directory
        self.record = directory / "managed-process.json"
        self.log = directory / "managed-remote.log"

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

    def start(self, proxy="", version=None):
        if self.owned():
            return {"ok": True, "already_running": True}
        if self.external():
            return {"ok": False, "error": "检测到外部官方远程客户端。请在原终端停止，RDC Tools 不会接管或关闭它。"}
        command, node = self._npx_and_node()
        if not command or not node:
            return {"ok": False, "error": "找不到 Node.js/npx，请安装官方支持的 Node.js 22.12+。"}
        package = "@wonderwhy-er/desktop-commander@" + (version or "latest")
        if not re.fullmatch(r"@wonderwhy-er/desktop-commander@(latest|\d+\.\d+\.\d+(?:-[\w.-]+)?)", package):
            return {"ok": False, "error": "无效官方客户端版本"}
        env = os.environ.copy()
        for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy", "NO_PROXY", "no_proxy", "NODE_OPTIONS", "NODE_USE_ENV_PROXY"):
            env.pop(key, None)
        env["PATH"] = str(Path(node).parent) + os.pathsep + env.get("PATH","")
        try:
            result = subprocess.run([node,"--version"], env=env, capture_output=True, text=True, timeout=5,
                 creationflags=0x08000000 if os.name == "nt" else 0)
            match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)(?:-.*)?", result.stdout.strip())
            if not match:
                raise ValueError("unknown Node version")
            version_tuple = tuple(map(int,match.groups()))
            if version_tuple < (22,12,0):
                return {"ok":False,"error":"官方客户端需要 Node.js 22.12 或更高版本"}
            if proxy and not (version_tuple[0] == 22 and version_tuple >= (22,21,0) or version_tuple >= (24,5,0)):
                return {"ok":False,"error":"配置代理时需要 Node.js 22.21+（22 LTS）或 24.5+，请更新 Node.js"}
        except (subprocess.SubprocessError,OSError,ValueError):
            return {"ok":False,"error":"无法确认 Node.js 版本"}
        if proxy:
            env.update(HTTP_PROXY=proxy, HTTPS_PROXY=proxy, NODE_USE_ENV_PROXY="1")
        args = [command, "--yes", package, "remote"]
        if os.name == "nt":
            args = ["cmd.exe", "/d", "/c", subprocess.list2cmdline(args)]
        self.root.mkdir(parents=True, exist_ok=True)
        try:
            with self.log.open("wb") as stream:
                proc = subprocess.Popen(args, cwd=str(self.root), env=env, stdout=stream, stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL, start_new_session=os.name != "nt",
                    creationflags=0x08000000 if os.name == "nt" else 0)
            ps = psutil.Process(proc.pid)
            tmp = self.record.with_suffix(".tmp")
            tmp.write_text(json.dumps({"pid": proc.pid, "created": ps.create_time()}), encoding="utf-8")
            os.replace(tmp, self.record)
            return {"ok": True, "started": True}
        except (OSError, psutil.Error) as exc:
            return {"ok": False, "error": f"无法启动官方客户端：{exc}"}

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

    def ready(self, device_id):
        # Match a fresh, complete device ID only in this managed process's output.
        if not self.owned() or not device_id:
            return False
        lines = self.tail(250)
        ready = False
        for line in lines:
            if "Device ready" in line and device_id.lower() in line.lower():
                ready = True
            elif re.search(r"\b(disconnected|reconnecting|offline)\b", line, flags=re.I):
                ready = False
        return ready
