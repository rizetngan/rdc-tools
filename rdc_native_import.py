"""Explicit one-shot Windows accessibility import via a non-activating overlay.

The overlay is visible only during an explicit import request. Its button
starts the bounded foreground reader. No global key hook, browser profile,
debug protocol, credentials, clipboard or background browser scan.
"""
from __future__ import annotations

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
BROWSERS = {"chrome": "Chrome", "msedge": "Edge", "firefox": "Firefox",
            "brave": "Brave", "vivaldi": "Vivaldi", "opera": "Opera", "arc": "Arc"}
PRIVATE_FLAGS = {"chrome": "--incognito", "msedge": "--inprivate", "firefox": "-private-window"}
ERRORS = {
    "foreground": "请先切到本次打开的 Chrome、Edge、Firefox 或其他支持的浏览器，再点击读取浮窗。",
    "url": "当前页面不是本次打开的 RDC 详情页。请从软件重新打开详情，确认 GPT 账号与工作区后再读。",
    "document": "浏览器尚未提供可读取的网页内容；请等待页面加载完毕，再点击读取浮窗。",
    "list": "无法完整识别 RDC 已连接账号列表。请确认详情页已加载，并使用浏览器助手或手动导入。",
    "changed": "读取时页面或账户列表发生变化，请确认当前 GPT 后重试。",
    "timeout": "浏览器界面读取超时。请重试，或使用备用导入方式。",
    "unsupported": "当前系统或浏览器无法使用免扩展读取。请使用备用导入方式。",
}

def supported():
    return sys.platform == "win32" and all((BASE/"native-import"/n).is_file() for n in ("ReadRdc.exe","ReaderOverlay.exe"))


def installed_browsers():
    """Read only standard executable registration, never browser profile settings."""
    if sys.platform=="darwin":
        from rdc_mac_native import installed
        names={"chrome":"Google Chrome","msedge":"Microsoft Edge"}
        found=installed()
        for key,name in names.items():
            if key in found: continue
            for root in (Path("/Applications"),Path.home()/"Applications"):
                app=root/(name+".app")
                if app.is_dir():found[key]=app;break
        return found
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
    private = browser.startswith("private:")
    name = browser.split(":", 1)[1] if private else browser
    if private and name not in PRIVATE_FLAGS:
        raise ValueError("所选浏览器不支持独立授权窗口。")
    path = installed_browsers().get(name)
    if path is None:
        raise ValueError("所选浏览器未找到，请选择系统默认浏览器。")
    if sys.platform=="darwin":
        if private: raise ValueError("请在浏览器中选择所需的登录环境。")
        subprocess.Popen(["open","-a",str(path),url],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        return True
    subprocess.Popen([str(path), *([PRIVATE_FLAGS[name]] if private else []), url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)
    return True


def _capture(flow, cancelled, deadline=None):
    """Wait for the explicit overlay click; return only validated metadata."""
    if cancelled.is_set():
        return {"ok": False, "code": "changed"}
    try:
        with subprocess.Popen(
            [str(BASE / "native-import" / "ReaderOverlay.exe"), flow],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as child:
            deadline = time.monotonic() + TTL if deadline is None else deadline
            while not cancelled.is_set() and time.monotonic() < deadline:
                try:
                    raw, _ = child.communicate(timeout=.2)
                    if len(raw) > 32000 or child.returncode:
                        return {"ok": False, "code": "unsupported"}
                    payload = json.loads(raw.decode("utf-8-sig"))
                    if not isinstance(payload, dict):
                        raise ValueError("invalid response")
                    if payload.get("code")=="cancelled":
                        return {"ok":False,"code":"cancelled"}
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
        signal = threading.Event()
        flow = secrets.token_urlsafe(18)
        with self.lock:
            self.request, self.flow, self.signal, self.result = request, flow, signal, None
            self.status, self.expires = "waiting", time.monotonic()+TTL
            self.notice=False;deadline=self.expires
        self.thread = threading.Thread(target=self._listen, args=(request,flow,signal,deadline),
                                       daemon=True,name="gpt-import-overlay")
        self.thread.start()
        return (GPT_URL if target=="detail" else GPT_LIST_URL)+"#rdc-tools-import="+flow

    def _listen(self, request, flow, signal, deadline):
        try:
            result=_capture(flow,signal,deadline)
        except Exception:
            result={"ok":False,"code":"unsupported"}
        with self.lock:
            if self.request!=request or signal.is_set():
                return
            self.result=result
            self.status="done" if result.get("ok") else "failed"

    def poll(self, request):
        with self.lock:
            if not request or request != self.request:
                return {"ok": False, "error": "没有正在等待的免扩展导入。"}
            if time.monotonic()>=self.expires:
                self.cancel(request)
                return {"ok":False,"error":"读取请求已过期，请重新打开详情。"}
            if self.status=="failed":
                code=self.result.get("code")
                self.cancel(request)
                return {"ok":False,"error":"本次读取已取消。" if code=="cancelled" else ERRORS.get(code,ERRORS["unsupported"])}
            if self.status == "done":
                result = dict(self.result)
                self.cancel(request)
                return {**result, "pending": False}
            return {"ok": True, "pending": True, "native_state": self.status}

    def cancel(self, request=None):
        with self.lock:
            if request is not None and request != self.request:
                return
            if self.signal:
                self.signal.set()
            self.signal, self.request, self.result = None, None, None
            self.status, self.flow, self.expires = "idle", "", 0
