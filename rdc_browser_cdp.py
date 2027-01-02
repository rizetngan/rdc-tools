# -*- coding: utf-8 -*-
"""轻量 Chrome DevTools Protocol 客户端：标准库实现，无第三方依赖。

只服务于本工具自己的批量授权：用独立的临时浏览器配置启动本机 Chrome/Edge，
通过 CDP 在页面里填写登录表单并点击授权按钮。不读取用户日常浏览器的
Cookie、历史记录或密码，也不把任何页面内容写入磁盘或日志。
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from rdc_native_import import installed_browsers

# 支持自动登录的桌面浏览器（不支持 Google 登录，仅邮箱+密码）
AUTO_BROWSERS = {"chrome": "Chrome", "msedge": "Edge"}


class BrowserError(RuntimeError):
    """浏览器启动或连接失败。"""


class CDPError(RuntimeError):
    """CDP 调用失败。"""


def available_auto_browsers() -> dict[str, Path]:
    """返回已安装且支持自动化的浏览器，按 Chrome 优先排序。"""
    installed = installed_browsers()
    out: dict[str, Path] = {}
    for key in AUTO_BROWSERS:
        path = installed.get(key)
        if path:
            out[key] = path
    return out


def resolve_browser(browser: str = "auto") -> tuple[str, Path]:
    """把浏览器参数解析为（名称, 可执行文件路径）。"""
    installed = available_auto_browsers()
    if browser in ("", None, "auto", "default"):
        if not installed:
            raise BrowserError("未找到 Chrome 或 Edge，无法自动登录。")
        key = next(iter(installed))
        return key, installed[key]
    if isinstance(browser, str) and browser.startswith("private:"):
        browser = browser.split(":", 1)[1]
    if browser not in AUTO_BROWSERS:
        raise BrowserError("自动登录只支持 Chrome 或 Edge。")
    path = installed.get(browser)
    if not path:
        raise BrowserError("所选浏览器未安装，无法自动登录。")
    return browser, path


class _WebSocket:
    """最小 RFC6455 客户端：只收发文本帧，足够承载 CDP 的 JSON 消息。"""

    def __init__(self, url: str, timeout: float = 20.0):
        parts = urlsplit(url)
        if parts.scheme != "ws" or not parts.hostname:
            raise CDPError("无效的调试连接地址")
        self._host = parts.hostname
        self._port = parts.port or 80
        path = parts.path or "/"
        if parts.query:
            path += "?" + parts.query
        self._sock = socket.create_connection((self._host, self._port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        request = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {self._host}:{self._port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self._sock.sendall(request.encode("ascii"))
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self._sock.recv(4096)
            if not chunk:
                raise CDPError("调试连接握手失败")
            buf += chunk
            if len(buf) > 65536:
                raise CDPError("调试连接响应异常")
        head, _, rest = buf.partition(b"\r\n\r\n")
        first = head.split(b"\r\n", 1)[0]
        if b" 101 " not in first:
            raise CDPError("调试连接被拒绝")
        self._buf = rest
        self._send_lock = threading.Lock()
        self._closed = False
        self._sock.settimeout(None)

    def _read_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            try:
                chunk = self._sock.recv(max(4096, n - len(self._buf)))
            except OSError as exc:
                raise OSError("调试连接已关闭") from exc
            if not chunk:
                raise OSError("调试连接已关闭")
            self._buf += chunk
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def _read_frame(self) -> tuple[bool, int, bytes]:
        head = self._read_exact(2)
        fin = bool(head[0] & 0x80)
        opcode = head[0] & 0x0F
        masked = bool(head[1] & 0x80)
        length = head[1] & 0x7F
        if length == 126:
            length = struct.unpack(">H", self._read_exact(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", self._read_exact(8))[0]
        if length > 32 * 1024 * 1024:
            raise OSError("调试消息过大")
        mask = self._read_exact(4) if masked else None
        data = self._read_exact(length) if length else b""
        if masked and mask:
            data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        return fin, opcode, data

    def _send_frame(self, opcode: int, payload: bytes = b"") -> None:
        mask = os.urandom(4)
        n = len(payload)
        header = bytes([0x80 | opcode])
        if n < 126:
            header += bytes([0x80 | n])
        elif n < 65536:
            header += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            header += bytes([0x80 | 127]) + struct.pack(">Q", n)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        with self._send_lock:
            if self._closed:
                raise OSError("调试连接已关闭")
            self._sock.sendall(header + mask + masked)

    def send_text(self, text: str) -> None:
        self._send_frame(0x1, text.encode("utf-8"))

    def receive_text(self, timeout: float | None = None) -> str:
        """读取一条完整文本消息；ping/pong 与分片在这里处理。"""
        self._sock.settimeout(timeout)
        fragment = b""
        while True:
            fin, opcode, data = self._read_frame()
            if opcode == 0x9:  # ping
                try:
                    self._send_frame(0xA, data)
                except OSError:
                    pass
                continue
            if opcode == 0xA:  # pong
                continue
            if opcode == 0x8:  # close
                raise OSError("调试连接已关闭")
            if opcode in (0x1, 0x2):
                fragment = data
                if not fin:
                    continue
                return fragment.decode("utf-8", "replace")
            if opcode == 0x0:
                fragment += data
                if fin:
                    return fragment.decode("utf-8", "replace")

    def close(self) -> None:
        self._closed = True
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self._sock.close()
        except OSError:
            pass


class CDPClient:
    """浏览器级 CDP 会话，支持 flatten 模式的页面 sessionId。"""

    def __init__(self, ws_url: str, timeout: float = 20.0):
        self._ws = _WebSocket(ws_url, timeout=timeout)
        self._lock = threading.Lock()
        self._cv = threading.Condition(self._lock)
        self._next_id = 0
        self._pending: dict[int, dict] = {}
        self._closed = False
        self._reader = threading.Thread(target=self._read_loop, daemon=True, name="rdc-cdp-reader")
        self._reader.start()

    def _read_loop(self) -> None:
        try:
            while not self._closed:
                text = self._ws.receive_text(timeout=None)
                try:
                    msg = json.loads(text)
                except ValueError:
                    continue
                mid = msg.get("id")
                if mid is None:
                    continue  # 事件不用于驱动，页面状态靠轮询读取
                with self._cv:
                    # 保留条目直到等待方取走，否则等待条件永远看不到 done 标记。
                    entry = self._pending.get(mid)
                    if entry is not None:
                        if "error" in msg:
                            entry["error"] = msg.get("error") or {}
                        else:
                            entry["result"] = msg.get("result") or {}
                        entry["done"] = True
                        self._cv.notify_all()
        except (OSError, ValueError):
            pass
        finally:
            with self._cv:
                self._closed = True
                for entry in self._pending.values():
                    entry["error"] = {"message": "调试连接已关闭"}
                    entry["done"] = True
                self._cv.notify_all()

    def call(self, method: str, params: dict | None = None, session_id: str | None = None,
             timeout: float = 30.0) -> dict:
        with self._lock:
            if self._closed:
                raise CDPError("调试连接已关闭")
            self._next_id += 1
            mid = self._next_id
            self._pending[mid] = {"done": False, "result": None, "error": None}
            message: dict = {"id": mid, "method": method}
            if params:
                message["params"] = params
            if session_id:
                message["sessionId"] = session_id
        try:
            self._ws.send_text(json.dumps(message))
        except OSError as exc:
            with self._lock:
                self._pending.pop(mid, None)
            raise CDPError("无法发送调试命令") from exc
        with self._cv:
            ok = self._cv.wait_for(lambda: self._pending.get(mid, {}).get("done"), timeout=timeout)
            entry = self._pending.pop(mid, None)
            if not ok:
                raise CDPError("调试命令超时")
            if entry and entry.get("error"):
                raise CDPError(str((entry["error"] or {}).get("message") or "调试命令失败"))
            return (entry or {}).get("result") or {}

    def close(self) -> None:
        self._closed = True
        try:
            self._ws.close()
        except Exception:
            pass


def _win_foreground(pid: int) -> bool:
    """Windows：把指定进程的可见顶层窗口恢复到前台（用于同意页按钮启用）。"""
    if sys.platform != "win32" or not pid:
        return False
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        handles: list[int] = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def _callback(hwnd, _lparam):
            proc_id = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(proc_id))
            if proc_id.value == pid and user32.IsWindowVisible(hwnd):
                handles.append(int(hwnd))
            return True

        user32.EnumWindows(_callback, 0)
        ok = False
        for hwnd in handles:
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            if user32.SetForegroundWindow(hwnd):
                ok = True
        return ok
    except Exception:
        return False


class BrowserSession:
    """一个使用独立临时配置的 Chrome/Edge 实例。"""

    def __init__(self, browser: str = "auto", headless: bool = False, startup_timeout: float = 25.0):
        self.browser, self.path = resolve_browser(browser)
        self.headless = headless
        self.startup_timeout = startup_timeout
        self.proc: subprocess.Popen | None = None
        self.profile_dir: Path | None = None
        self.cdp: CDPClient | None = None
        self.session_id: str | None = None

    # ------------------------------------------------------------ 生命周期

    def start(self) -> "BrowserSession":
        self.profile_dir = Path(tempfile.mkdtemp(prefix="rdc-auth-"))
        args = [
            str(self.path),
            "--remote-debugging-port=0",
            f"--user-data-dir={self.profile_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-sync",
            "--disable-extensions",
            "--disable-default-apps",
            "--disable-background-networking",
            "--disable-component-update",
            "--disable-features=Translate,MediaRouter,OptimizationHints",
            "--window-size=1100,820",
            "--window-position=60,60",
        ]
        if self.headless:
            args += ["--headless=new", "--disable-gpu"]
        args.append("about:blank")
        creationflags = 0x08000000 if sys.platform == "win32" else 0
        try:
            self.proc = subprocess.Popen(
                args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, creationflags=creationflags, close_fds=True,
            )
        except OSError as exc:
            self.cleanup()
            raise BrowserError("无法启动浏览器。") from exc
        port_file = self.profile_dir / "DevToolsActivePort"
        deadline = time.monotonic() + self.startup_timeout
        port = None
        ws_path = ""
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                self.cleanup()
                raise BrowserError("浏览器启动后立即退出。")
            try:
                lines = port_file.read_text(encoding="utf-8").splitlines()
            except OSError:
                lines = []
            if len(lines) >= 2 and lines[0].strip().isdigit():
                port = int(lines[0].strip())
                ws_path = lines[1].strip()
                break
            time.sleep(0.15)
        if not port or not ws_path:
            self.cleanup()
            raise BrowserError("浏览器调试端口未就绪。")
        try:
            self.cdp = CDPClient(f"ws://127.0.0.1:{port}{ws_path}")
            page = None
            targets = self.cdp.call("Target.getTargets").get("targetInfos") or []
            for target in targets:
                if target.get("type") == "page":
                    page = target
                    break
            if page is None:
                created = self.cdp.call("Target.createTarget", {"url": "about:blank"})
                page = {"targetId": created.get("targetId", "")}
            attached = self.cdp.call("Target.attachToTarget", {"targetId": page["targetId"], "flatten": True})
            self.session_id = attached.get("sessionId")
            if not self.session_id:
                raise CDPError("无法附加到浏览器页面")
            self.cdp.call("Page.enable", session_id=self.session_id)
            self.cdp.call("Runtime.enable", session_id=self.session_id)
        except Exception as exc:
            self.cleanup()
            raise BrowserError("无法连接浏览器调试接口。") from exc
        return self

    def cleanup(self) -> None:
        if self.cdp is not None:
            try:
                self.cdp.close()
            except Exception:
                pass
            self.cdp = None
        if self.proc is not None:
            try:
                if self.proc.poll() is None:
                    self.proc.terminate()
                    try:
                        self.proc.wait(timeout=4)
                    except subprocess.TimeoutExpired:
                        self.proc.kill()
                        self.proc.wait(timeout=4)
            except Exception:
                pass
            self.proc = None
        if self.profile_dir is not None:
            for _ in range(5):
                try:
                    shutil.rmtree(self.profile_dir, ignore_errors=False)
                    break
                except OSError:
                    time.sleep(0.2)
            self.profile_dir = None

    def close(self) -> None:
        if self.cdp is not None:
            try:
                self.cdp.call("Browser.close", timeout=5)
            except Exception:
                pass
        self.cleanup()

    # ------------------------------------------------------------ 页面操作

    def navigate(self, url: str, timeout: float = 30.0) -> None:
        if not self.cdp or not self.session_id:
            raise CDPError("浏览器尚未连接")
        self.cdp.call("Page.navigate", {"url": url}, session_id=self.session_id, timeout=timeout)

    def evaluate(self, expression: str, timeout: float = 20.0):
        if not self.cdp or not self.session_id:
            raise CDPError("浏览器尚未连接")
        result = self.cdp.call(
            "Runtime.evaluate",
            {"expression": expression, "returnByValue": True, "awaitPromise": True},
            session_id=self.session_id, timeout=timeout,
        )
        if result.get("exceptionDetails"):
            raise CDPError("页面脚本执行失败")
        return (result.get("result") or {}).get("value")

    def bring_to_front(self) -> bool:
        """让页面可见并尽量把浏览器窗口置于前台。"""
        if not self.cdp or not self.session_id:
            return False
        try:
            self.cdp.call("Page.bringToFront", session_id=self.session_id, timeout=5)
        except Exception:
            pass
        ok = False
        try:
            self.evaluate("(function(){try{window.focus();return document.hasFocus();}catch(e){return false;}})()", timeout=5)
        except Exception:
            pass
        if self.proc is not None and sys.platform == "win32":
            ok = _win_foreground(self.proc.pid)
        return ok
