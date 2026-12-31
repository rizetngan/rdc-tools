"""Explicit one-shot Windows accessibility import; never accesses browser profiles.

A temporary OS hotkey is registered only during an import. The user selects
the browser page and presses it. A bounded child process reads accessibility
labels from that foreground window only, after verifying the marked URL.
No browser injection, debug protocol, clipboard or credential access.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import time
import webbrowser

from rdc_gpt_bridge import GPT_URL, GPT_LIST_URL, TTL, validated_emails
from rdc_gpt_import import HEADER

BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
HOTKEY = "Ctrl + Alt + R"
BROWSERS = {"chrome": "Chrome", "msedge": "Edge", "firefox": "Firefox",
            "brave": "Brave", "vivaldi": "Vivaldi", "opera": "Opera", "arc": "Arc"}
ERRORS = {
    "foreground": "请先切到本次打开的 Chrome、Edge、Firefox 或其他支持的浏览器，再按快捷键。",
    "url": "当前页面不是本次打开的 RDC 详情页。请从软件重新打开详情，确认 GPT 账号与工作区后再读。",
    "document": "浏览器尚未提供可读取的网页内容；请等待页面加载完毕，再按快捷键。",
    "list": "无法完整识别 RDC 已连接账号列表。请确认详情页已加载，并使用浏览器助手或手动导入。",
    "changed": "读取时页面或账户列表发生变化，请确认当前 GPT 后重试。",
    "timeout": "浏览器界面读取超时。请重试，或使用备用导入方式。",
    "unsupported": "当前系统或浏览器无法使用免扩展读取。请使用备用导入方式。",
}

def supported():
    return sys.platform == "win32" and (BASE / "native-import" / "ReadRdc.exe").is_file()


def installed_browsers():
    """Read only standard executable registration, never browser profile settings."""
    if sys.platform != "win32":
        return {}
    import winreg
    found = {}
    for name in BROWSERS:
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for view in (0, winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                try:
                    with winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths" + "\\" + name + ".exe", 0,
                                        winreg.KEY_READ | view) as key:
                        raw, _ = winreg.QueryValueEx(key, "")
                    path = Path(os.path.expandvars(raw.strip('"')))
                    if path.is_file() and path.name.casefold() == name + ".exe":
                        found[name] = path
                        break
                except (OSError, TypeError, AttributeError):
                    continue
            if name in found:
                break
    return found


def launch_browser(url, browser="default"):
    if browser == "default":
        return webbrowser.open(url)
    path = installed_browsers().get(browser)
    if path is None:
        raise ValueError("所选浏览器未找到，请选择系统默认浏览器。")
    subprocess.Popen([str(path), url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)
    return True


def _capture(flow, cancelled):
    """Pass only the random request marker, never account info, to the child."""
    if cancelled.is_set():
        return {"ok": False, "code": "changed"}
    try:
        with subprocess.Popen(
            [str(BASE / "native-import" / "ReadRdc.exe"), flow],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as child:
            deadline = time.monotonic() + 12
            while not cancelled.is_set() and time.monotonic() < deadline:
                try:
                    raw, _ = child.communicate(timeout=.2)
                    if len(raw) > 32000 or child.returncode:
                        return {"ok": False, "code": "unsupported"}
                    payload = json.loads(raw.decode("utf-8-sig"))
                    if not isinstance(payload, dict):
                        raise ValueError("invalid response")
                    if payload.get("ok") is True:
                        browser = BROWSERS.get(payload.get("browser"))
                        if not browser:
                            raise ValueError("unknown browser")
                        emails = validated_emails(payload.get("emails"))
                        return {"ok": True, "browser": browser, "text": HEADER+"\n"+"\n".join(emails),
                                "count": len(emails)}
                    return {"ok": False, "code": payload.get("code") if payload.get("code") in ERRORS else "unsupported"}
                except subprocess.TimeoutExpired:
                    continue
            child.kill()
            child.communicate()
            return {"ok": False, "code": "changed" if cancelled.is_set() else "timeout"}
    except (OSError, ValueError, UnicodeError, TypeError):
        return {"ok": False, "code": "unsupported"}


class NativeImportSession:
    def __init__(self):
        self.lock = threading.RLock()
        self.request = None
        self.signal = None
        self.result = None
        self.status = "idle"
        self.thread = None
        self.notice = False
        self.flow = ""
        self.expires = 0.0

    def open(self, request, target="detail"):
        if not supported():
            raise ValueError(ERRORS["unsupported"])
        if not isinstance(request, str) or not 1 <= len(request) <= 80 or target not in ("detail", "list"):
            raise ValueError("无效导入请求。")
        self.cancel()
        previous = self.thread
        if previous and previous.is_alive():
            previous.join(1.0)
        signal, ready = threading.Event(), threading.Event()
        flow = secrets.token_urlsafe(18)
        with self.lock:
            self.request, self.flow, self.signal, self.result = request, flow, signal, None
            self.status, self.expires = "waiting", time.monotonic()+TTL
            self.notice = False
            deadline = self.expires
        self.thread = threading.Thread(target=self._listen, args=(request, flow, signal, ready, deadline),
                         daemon=True, name="gpt-import-hotkey")
        self.thread.start()
        if not ready.wait(3):
            self.cancel(request)
            raise ValueError("无法注册本次读取快捷键，请使用备用导入。")
        with self.lock:
            if self.request != request or self.status == "hotkey_error":
                self.cancel(request)
                raise ValueError("读取快捷键被其他软件占用，请使用备用导入。")
        return (GPT_URL if target == "detail" else GPT_LIST_URL)+"#rdc-tools-import="+flow

    def _listen(self, request, flow, signal, ready, deadline):
        registered = False
        try:
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            hotkey_id = 0x5244
            msg = wt.MSG()
            user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
            registered = bool(user32.RegisterHotKey(None, hotkey_id, 0x4000 | 0x0001 | 0x0002, ord("R")))
            if not registered:
                with self.lock:
                    if self.request == request:
                        self.status = "hotkey_error"
                return
            ready.set()
            while not signal.is_set() and time.monotonic() < deadline:
                if not user32.PeekMessageW(ctypes.byref(msg), None, 0x0312, 0x0312, 1):
                    signal.wait(.08)
                    continue
                if msg.wParam != hotkey_id or signal.is_set():
                    continue
                with self.lock:
                    if self.request != request:
                        break
                    self.status = "reading"
                    self.notice = False
                result = _capture(flow, signal)
                with self.lock:
                    if self.request != request or signal.is_set():
                        break
                    self.result = result
                    self.status = "done" if result.get("ok") else "retry"
                    self.notice = True
                if result.get("ok"):
                    break
            with self.lock:
                if self.request == request and self.status not in ("done", "hotkey_error") and not signal.is_set():
                    self.status = "expired"
        except Exception:
            with self.lock:
                if self.request == request and not signal.is_set():
                    self.status = "hotkey_error"
        finally:
            if registered:
                user32.UnregisterHotKey(None, hotkey_id)
            ready.set()

    def poll(self, request):
        with self.lock:
            if not request or request != self.request:
                return {"ok": False, "error": "没有正在等待的免扩展导入。"}
            if self.status in ("expired", "hotkey_error") or time.monotonic() >= self.expires:
                self.cancel(request)
                return {"ok": False, "error": "读取请求已过期或快捷键不可用，请重新打开详情。"}
            if self.status == "done":
                result = dict(self.result)
                self.cancel(request)
                return {**result, "pending": False}
            if self.status == "retry":
                notify = self.notice
                self.notice = False
                return {"ok": True, "pending": True, "native_state": "retry", "notify": notify,
                        "hint": ERRORS.get(self.result.get("code"), ERRORS["unsupported"])}
            return {"ok": True, "pending": True, "native_state": self.status}

    def cancel(self, request=None):
        with self.lock:
            if request is not None and request != self.request:
                return
            if self.signal:
                self.signal.set()
            self.signal, self.request, self.result = None, None, None
            self.status, self.flow, self.expires = "idle", "", 0
