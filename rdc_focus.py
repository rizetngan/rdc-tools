"""Return the user's explicitly initiated auth flow to the existing app window."""
from __future__ import annotations
import ctypes
import os
import sys


def _flash_if_allowed(window):
    native = getattr(window, "native", None)
    if native is None:
        return
    try:
        hwnd = int(native.Handle.ToInt64())
        if not hwnd:
            return
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        user32.GetWindowThreadProcessId.restype = ctypes.c_uint32
        pid = ctypes.c_uint32()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value != os.getpid():
            return
        user32.GetForegroundWindow.restype = ctypes.c_void_p
        if user32.GetForegroundWindow() == hwnd:
            return
        class FlashInfo(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint32), ("hwnd", ctypes.c_void_p), ("flags", ctypes.c_uint32),
                        ("count", ctypes.c_uint32), ("timeout", ctypes.c_uint32)]
        user32.FlashWindowEx.argtypes = [ctypes.POINTER(FlashInfo)]
        user32.FlashWindowEx.restype = ctypes.c_int
        info = FlashInfo(ctypes.sizeof(FlashInfo), hwnd, 3, 3, 0)
        user32.FlashWindowEx(ctypes.byref(info))
    except Exception:
        pass


def should_return(interactive, result):
    return bool(interactive and result.get("official_ok") and not result.get("stale") and not result.get("demo"))


def bring_back(window, *, platform=None):
    """Best effort OS-native activation. Never closes the browser or pins the app."""
    if window is None:
        return
    platform = sys.platform if platform is None else platform
    if platform == "darwin":
        try:
            from AppKit import NSApplication, NSInformationalRequest
            from PyObjCTools import AppHelper
            def main():
                try:
                    native = getattr(window, "native", None)
                    if native is None:
                        window.show()
                        return
                    if native.isMiniaturized():
                        native.deminiaturize_(None)
                    native.makeKeyAndOrderFront_(None)
                    app = NSApplication.sharedApplication()
                    if hasattr(app, "activate"):
                        app.activate()
                    else:
                        app.activateIgnoringOtherApps_(True)
                    if not app.isActive():
                        app.requestUserAttention_(NSInformationalRequest)
                except Exception:
                    # A denied focus request must not turn successful auth into failure.
                    pass
            AppHelper.callAfter(main)
        except Exception:
            pass
        return
    try:
        native = getattr(window, "native", None)
        if native is not None and str(getattr(native, "WindowState", "")) == "Minimized":
            window.restore()
        window.show()
        if platform == "win32":
            _flash_if_allowed(window)
    except Exception:
        pass
