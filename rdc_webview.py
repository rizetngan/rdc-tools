"""Windows Evergreen WebView2 preflight; do not fall back to legacy MSHTML."""
from __future__ import annotations

KEY = r"Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
DOWNLOAD = "https://developer.microsoft.com/microsoft-edge/webview2/"

def version_present(version):
    try:
        parts = tuple(int(x) for x in version.split("."))
        return len(parts) == 4 and all(x >= 0 for x in parts) and any(parts)
    except (AttributeError, TypeError, ValueError):
        return False

def runtime_version(registry):
    for root, path in ((registry.HKEY_LOCAL_MACHINE, KEY.replace("Software\\", "Software\\WOW6432Node\\", 1)),
                       (registry.HKEY_CURRENT_USER, KEY),
                       (registry.HKEY_LOCAL_MACHINE, KEY)):
        try:
            with registry.OpenKey(root, path) as handle:
                value, _ = registry.QueryValueEx(handle, "pv")
                if version_present(value):
                    return value
        except OSError:
            continue
    return None

def ensure_webview2():
    import ctypes
    import webbrowser
    import winreg
    if runtime_version(winreg):
        return True
    # User decides whether to open Microsoft's official download page. No silent install.
    result = ctypes.windll.user32.MessageBoxW(
        None, "RDC Tools 需要 Microsoft Edge WebView2 Evergreen Runtime。\n"
        "是否打开微软官方下载页面？安装后重新启动 RDC Tools。",
        "RDC Tools · 缺少 WebView2", 0x04 | 0x30)
    if result == 6:
        webbrowser.open(DOWNLOAD)
    return False
