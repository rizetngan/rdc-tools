"""Sync only the RDC Tools native Windows title bar with the rendered theme."""
from __future__ import annotations
import ctypes
import os
import sys
from ctypes import wintypes


def effective_theme(mode: str) -> str:
    if mode in ("light", "dark"):
        return mode
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
                return "dark" if winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0 else "light"
        except (OSError, ValueError):
            pass
    return "light"


def _colorref(rgb: int) -> int:
    return ((rgb >> 16) & 0xFF) | (rgb & 0xFF00) | ((rgb & 0xFF) << 16)


def frame_attributes(dark: bool, build: int):
    """Microsoft DWM attributes; Windows 10 19045 supports 20 in live test.

    Explicit caption/text colors are documented from Windows 11 build 22000.
    Earlier Windows fall back to the OS's native dark/light title-bar palettes.
    """
    out = [(20, int(dark))]
    if build >= 22000:
        out.extend([(35, _colorref(0x1B222C if dark else 0xFFFFFF)),
                    (36, _colorref(0xEDF2FA if dark else 0x18212F))])
    return out


def native_hwnd(window) -> int:
    try:
        handle = window.native.Handle
        return int(handle.ToInt64())
    except (AttributeError, ValueError, TypeError, RuntimeError):
        return 0
    except Exception:
        # A native window can become unavailable during close or startup.
        return 0


def apply_frame_theme(hwnd: int, mode: str) -> dict:
    if mode not in ("light", "dark"):
        return {"ok": False, "applied": False}
    if sys.platform != "win32":
        return {"ok": True, "supported": False, "applied": False}
    if not hwnd:
        return {"ok": True, "supported": True, "applied": False}
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
        owner = user32.GetWindowThreadProcessId
        owner.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
        owner.restype = wintypes.DWORD
        pid = wintypes.DWORD(0)
        if not owner(hwnd, ctypes.byref(pid)) or pid.value != os.getpid():
            return {"ok": True, "supported": True, "applied": False}
        setter = dwmapi.DwmSetWindowAttribute
        setter.argtypes = (wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)
        setter.restype = ctypes.c_long
        results = []
        for attr, payload in frame_attributes(mode == "dark", sys.getwindowsversion().build):
            value = ctypes.c_uint32(payload)
            results.append(setter(hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)) == 0)
        return {"ok": True, "supported": bool(results and results[0]), "applied": bool(results and results[0])}
    except (OSError, AttributeError, ValueError, TypeError):
        return {"ok": True, "supported": False, "applied": False}
