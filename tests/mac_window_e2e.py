"""Native AppKit regression using isolated preview data on a disposable Mac runner.

Red close is performed through NSWindow; the Dock reopen is dispatched through
the actual installed application delegate. No real RDC account or agent is used.
"""
import os
import runpy
import shutil
import sys
import threading
import time
import traceback
from pathlib import Path

if sys.platform != "darwin" or os.environ.get("GITHUB_ACTIONS") != "true":
    raise SystemExit("Disposable macOS runner only")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import webview
from AppKit import NSApplication
from PyObjCTools import AppHelper
from rdc_instance import InstanceLock
from rdc_preview import PreviewCore

ns = runpy.run_path(str(Path(__file__).resolve().parents[1] / "rdc_gui.pyw"))
preview = PreviewCore()
lock = InstanceLock(preview.data_dir)
assert lock.acquire()
app = ns["RDCApp"](preview, lock)
# No external update HTTP call in this native window test.
app.api._updates.check = lambda force=False: {"ok": True, "available": False}
original_start = webview.start
errors = []
completed = threading.Event()


def on_main(fn):
    ready = threading.Event()
    value = []
    def invoke():
        try:
            value.append(fn())
        except BaseException as exc:
            value.append(exc)
        finally:
            ready.set()
    AppHelper.callAfter(invoke)
    assert ready.wait(12), "AppKit main thread did not respond"
    if isinstance(value[0], BaseException):
        raise value[0]
    return value[0]


def until(predicate, label):
    end = time.monotonic() + 12
    while time.monotonic() < end:
        if on_main(predicate):
            return
        time.sleep(0.1)
    raise AssertionError(label)


def verify():
    try:
        assert app.window.events.shown.wait(15), "native window was not created"
        native = app.window.native
        cocoa = on_main(NSApplication.sharedApplication)
        def visible():
            return native.isVisible() and not native.isMiniaturized() and not cocoa.isHidden()
        until(lambda: app.tray is not None and app.tray.visible, "menu-bar item not visible")
        background = "--background" in sys.argv
        if background:
            until(lambda: not native.isVisible(), "background start unexpectedly visible")
            on_main(lambda: cocoa.delegate().applicationShouldHandleReopen_hasVisibleWindows_(cocoa, False))
        until(visible, "window not visible on launch/reopen")
        # Real native red close and yellow minimize both keep the same panel.
        for restore in (
            lambda: on_main(lambda: cocoa.delegate().applicationShouldHandleReopen_hasVisibleWindows_(cocoa, False)),
            app._tray_show,
            lock.request_show,
        ):
            on_main(lambda: native.performClose_(None))
            until(native.isMiniaturized, "red close did not minimize to Dock")
            assert app.window.native is native and not app._quitting
            restore()
            until(visible, "closed window could not be restored")
        on_main(lambda: native.miniaturize_(None))
        until(native.isMiniaturized, "yellow minimize did not work")
        app._tray_show()
        until(visible, "yellow-minimized window could not be restored")
        on_main(lambda: cocoa.hide_(None))
        until(cocoa.isHidden, "application hide did not work")
        app._tray_show()
        until(visible, "hidden application could not be restored")
        # Dock remains available even if the tray becomes unavailable.
        app._tray_ready = False
        on_main(lambda: native.performClose_(None))
        until(native.isMiniaturized, "close without tray did not minimize")
        on_main(lambda: cocoa.delegate().applicationShouldHandleReopen_hasVisibleWindows_(cocoa, False))
        until(visible, "Dock reopen without tray failed")
        assert app.window.native is native and not app._quitting
        assert preview.overview()["runtime"]["running"]
        # Native application quit is not converted into a minimized window.
        assert on_main(lambda: cocoa.delegate().applicationShouldTerminate_(cocoa))
        assert app._quitting
        print("PASS native red close, yellow minimize, startup hiding, Dock delegate, tray, single-instance reopen, Cmd+H, tray unavailable, explicit quit allowed; same panel preserved", flush=True)
    except BaseException:
        errors.append(traceback.format_exc())
    finally:
        app._quitting = True
        try:
            on_main(lambda: app.window.native.close())
        except BaseException:
            errors.append(traceback.format_exc())
        completed.set()


def test_start(callback, *args, **kwargs):
    def ready():
        threading.Thread(target=callback, daemon=True).start()
        verify()
    return original_start(ready, *args, **kwargs)


try:
    webview.start = test_start
    app.run(background="--background" in sys.argv)
    if not completed.wait(5):
        errors.append("native regression failed to complete")
    if errors:
        raise AssertionError("\n".join(errors))
finally:
    webview.start = original_start
    lock.release()
    shutil.rmtree(preview.data_dir, ignore_errors=True)
