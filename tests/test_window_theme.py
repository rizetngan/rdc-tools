"""Theme mapping and native Windows title bar regression (isolated window)."""
import ctypes
import sys
import unittest
from unittest.mock import patch
from ctypes import wintypes
from rdc_window_theme import effective_theme, frame_attributes, native_hwnd, apply_frame_theme


class WindowThemeTests(unittest.TestCase):
    def test_explicit_modes_and_palette(self):
        self.assertEqual(effective_theme("light"), "light")
        self.assertEqual(effective_theme("dark"), "dark")
        self.assertEqual(frame_attributes(True, 19045), [(20, 1)])
        self.assertEqual(frame_attributes(False, 19045), [(20, 0)])
        self.assertEqual(frame_attributes(True, 22631)[0], (20, 1))
        self.assertEqual(frame_attributes(False, 22631)[0], (20, 0))
        self.assertNotEqual(frame_attributes(True, 22631)[1:], frame_attributes(False, 22631)[1:])
        self.assertEqual(native_hwnd(None), 0)
        self.assertFalse(apply_frame_theme(0, "bogus")["ok"])

    @unittest.skipUnless(sys.platform == "win32", "Windows DWM integration only")
    def test_real_titlebar_switch_both_directions(self):
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        dwm = ctypes.WinDLL("dwmapi", use_last_error=True)
        create = user32.CreateWindowExW
        create.argtypes = (wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
                           wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                           wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p)
        create.restype = wintypes.HWND
        hwnd = create(0, "STATIC", "RDC synthetic theme test", 0x00CF0000,
                      40, 40, 320, 140, None, None, None, None)
        self.assertTrue(hwnd)
        user32.DestroyWindow.argtypes = (wintypes.HWND,)
        user32.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
        getter = dwm.DwmGetWindowAttribute
        getter.argtypes = (wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)
        getter.restype = ctypes.c_long
        try:
            user32.ShowWindow(hwnd, 4)  # no activation
            for mode, expected in (("dark", 1), ("light", 0), ("dark", 1)):
                result = apply_frame_theme(hwnd, mode)
                self.assertTrue(result["applied"], result)
                value = ctypes.c_uint32()
                self.assertEqual(getter(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value)), 0)
                self.assertEqual(value.value, expected)
        finally:
            user32.DestroyWindow(hwnd)


if __name__ == "__main__":
    unittest.main()
