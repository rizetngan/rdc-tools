import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from rdc_focus import bring_back, minimize_to_dock, install_macos_reopen, request_macos_quit


class MacWindowTests(unittest.TestCase):
    def setUp(self):
        self.native = Mock()
        self.native.isMiniaturized.return_value = False
        self.app = Mock()
        self.app.isHidden.return_value = False
        self.app.isActive.return_value = True
        self.window = SimpleNamespace(native=self.native)
        self.callbacks = []
        modules = {
            "AppKit": SimpleNamespace(NSApplication=SimpleNamespace(sharedApplication=lambda: self.app),
                                      NSInformationalRequest=10),
            "PyObjCTools": SimpleNamespace(AppHelper=SimpleNamespace(callAfter=self.callbacks.append)),
            "objc": SimpleNamespace(super=super),
        }
        self.addCleanup(patch.stopall)
        patch.dict(sys.modules, modules).start()

    def test_close_minimizes_on_main_queue_and_keeps_window(self):
        minimize_to_dock(self.window)
        self.native.miniaturize_.assert_not_called()
        self.callbacks.pop()()
        self.native.miniaturize_.assert_called_once_with(None)
        self.native.orderOut_.assert_not_called()
        self.native.close.assert_not_called()

    def test_restore_hidden_or_minimized_before_raising(self):
        self.native.isMiniaturized.return_value = True
        self.app.isHidden.return_value = True
        bring_back(self.window, platform="darwin")
        self.native.makeKeyAndOrderFront_.assert_not_called()
        self.callbacks.pop()()
        self.app.unhide_.assert_called_once_with(None)
        self.native.deminiaturize_.assert_called_once_with(None)
        self.native.makeKeyAndOrderFront_.assert_called_once_with(None)
        self.app.activate.assert_called_once()
        self.native.setFrame_display_.assert_not_called()

    def test_already_visible_is_not_resized_or_deminiaturized(self):
        bring_back(self.window, platform="darwin")
        self.callbacks.pop()()
        self.native.deminiaturize_.assert_not_called()
        self.app.unhide_.assert_not_called()
        self.native.makeKeyAndOrderFront_.assert_called_once_with(None)

    def test_explicit_quit_runs_on_Main_queue(self):
        request_macos_quit()
        self.app.terminate_.assert_not_called()
        self.callbacks.pop()()
        self.app.terminate_.assert_called_once_with(None)

    def test_dock_reopen_is_single_existing_window_and_inherits_delegate(self):
        class OriginalDelegate:
            def applicationShouldTerminate_(self, app):
                return 'original-termination'
        browser = SimpleNamespace(AppDelegate=OriginalDelegate)
        cocoa = SimpleNamespace(BrowserView=browser)
        show, quitting, begin_quit = Mock(), Mock(return_value=False), Mock()
        with patch.dict(sys.modules, {"webview": SimpleNamespace(), "webview.platforms": SimpleNamespace(),
                                      "webview.platforms.cocoa": cocoa}):
            install_macos_reopen(show, quitting, begin_quit)
        delegate = browser.AppDelegate()
        self.assertFalse(delegate.applicationShouldHandleReopen_hasVisibleWindows_(None, False))
        self.assertFalse(delegate.applicationShouldHandleReopen_hasVisibleWindows_(None, True))
        self.assertEqual(show.call_count, 2)
        quitting.return_value = True
        self.assertTrue(delegate.applicationShouldHandleReopen_hasVisibleWindows_(None, False))
        self.assertEqual(show.call_count, 2)
        self.assertEqual(delegate.applicationShouldTerminate_(None), 'original-termination')
        begin_quit.assert_called_once()


@unittest.skipUnless(sys.platform in ("win32", "darwin"), "native GUI import")
class CombinedLifecycleTests(unittest.TestCase):
    def test_begin_quit_cancels_batch_once_on_both_platforms(self):
        import runpy
        from pathlib import Path
        app_type = runpy.run_path(str(Path(__file__).resolve().parents[1] / "rdc_gui.pyw"))["RDCApp"]
        app = SimpleNamespace(_quitting=False, gpt_bridge=Mock(), native_import=Mock(), batch_auth=Mock())
        self.assertTrue(app_type._begin_quit(app))
        self.assertTrue(app._quitting)
        app.gpt_bridge.cancel.assert_called_once()
        app.native_import.cancel.assert_called_once()
        app.batch_auth.stop.assert_called_once()
        self.assertFalse(app_type._begin_quit(app))
        app.batch_auth.stop.assert_called_once()
