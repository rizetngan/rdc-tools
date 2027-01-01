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
