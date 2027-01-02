"""Explicit opt-in login launch of the panel, never a second remote watchdog."""
from __future__ import annotations
import os
from pathlib import Path
import plistlib
import subprocess
import sys

NAME = "RDC Tools"
LABEL = "com.rizetngan.rdc-tools.panel"


def hide_on_login(background: bool, config: dict) -> bool:
    """Preserve the historical tray behavior unless the user opts out."""
    return bool(background) and config.get("startup_minimized", True) is not False


def launch_command():
    if getattr(sys, "frozen", False):
        return [sys.executable, "--background"]
    return [sys.executable, str(Path(__file__).resolve().parent/"rdc_gui.pyw"), "--background"]


def configure_login(enabled: bool):
    """Only user-triggered preference changes call this on Windows/macOS."""
    if sys.platform == "win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, subprocess.list2cmdline(launch_command()))
            else:
                try: winreg.DeleteValue(key, NAME)
                except FileNotFoundError: pass
    elif sys.platform == "darwin":
        p=Path.home()/"Library"/"LaunchAgents"/(LABEL+".plist")
        if enabled:
            p.parent.mkdir(parents=True,exist_ok=True)
            tmp=p.with_suffix(".tmp")
            tmp.write_bytes(plistlib.dumps({"Label":LABEL,"ProgramArguments":launch_command(),"RunAtLoad":True,"KeepAlive":False}))
            os.replace(tmp,p)
        else:
            p.unlink(missing_ok=True)
    else:
        raise OSError("系统登录自启仅支持 Windows/macOS")


class StartupNetworkGate:
    """Optional Windows V2rayN gate. Never starts or configures the VPN."""
    INTERFACE = "singbox_tun"
    HOST = "127.0.0.1"
    PORT = 10808

    def __init__(self):
        self.reset()

    def reset(self):
        self.waiting = False
        self.next_check = 0.0
        self.failures = 0
        self.reason = ""

    @staticmethod
    def local_ready():
        import psutil
        import socket
        try:
            up = any(name.casefold() == StartupNetworkGate.INTERFACE and stat.isup
                     for name, stat in psutil.net_if_stats().items())
        except (OSError, psutil.Error):
            up = False
        if not up: return False, "tun"
        try:
            with socket.create_connection((StartupNetworkGate.HOST, StartupNetworkGate.PORT), timeout=1):
                pass
        except OSError:
            return False, "port"
        return True, ""

    def allow(self, now, remote_probe):
        if now < self.next_check: return False
        local, reason = self.local_ready()
        if local:
            try:
                local = remote_probe() == 200
            except Exception:
                local = False
            reason = "" if local else "remote"
        if local:
            self.reset()
            return True
        self.waiting = True
        self.reason = reason
        self.next_check = now + min(120, 5 * 2 ** min(self.failures, 5))
        self.failures += 1
        return False
