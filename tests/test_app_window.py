"""Проверки режима «рядом с КИС» на собственном тестовом окне за пределами экрана."""
import ctypes
import os
import unittest
from ctypes import wintypes as wt

from operator_app.desktop import AppWindow


@unittest.skipUnless(os.name == "nt", "Закрепление окна использует Win32")
class WindowTests(unittest.TestCase):
    def setUp(self):
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        self.user.CreateWindowExW.restype = wt.HWND
        # WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW, WS_POPUP. Не отображаем на панели задач.
        handle = self.user.CreateWindowExW(
            0x08000080, "STATIC", "Картотека · Тест", 0x80000000,
            -20000, -20000, 1156, 698, None, None, None, None)
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        self.hwnd = wt.HWND(handle)
        self.addCleanup(self.user.DestroyWindow, self.hwnd)
        self.user.ShowWindow(self.hwnd, 4)  # SW_SHOWNOACTIVATE
        self.window = AppWindow()
        self.window.pid = os.getpid()

    def bounds(self):
        r = wt.RECT()
        self.assertTrue(self.user.GetWindowRect(self.hwnd, ctypes.byref(r)))
        return r.left, r.top, r.right - r.left, r.bottom - r.top

    def pinned(self):
        return bool(self.user.GetWindowLongW(self.hwnd, -20) & 0x0008)  # WS_EX_TOPMOST

    def test_fold_repeated_pin_and_restore(self):
        original = self.bounds()
        self.assertFalse(self.pinned())
        self.assertTrue(self.window.resize(True))
        narrow = self.bounds()
        self.assertEqual(402, narrow[2])
        self.assertEqual(original[0] + original[2], narrow[0] + narrow[2])
        self.assertTrue(self.pinned())
        self.assertTrue(self.window.set_topmost(True))
        self.assertEqual(narrow, self.bounds())
        self.assertTrue(self.window.resize(False))
        self.assertFalse(self.pinned())
        self.assertEqual(original, self.bounds())

    def test_manual_width_and_loss_of_focus_do_not_move_or_activate(self):
        original = self.bounds()
        active = self.user.GetActiveWindow()
        for enabled in (True, True, False):
            self.assertTrue(self.window.set_topmost(enabled))
            self.assertEqual(enabled, self.pinned())
            self.assertEqual(original, self.bounds())
            self.assertEqual(active, self.user.GetActiveWindow())

    def test_ignore_unrelated_window_and_inactive_session(self):
        self.user.SetWindowTextW(self.hwnd, "Другое окно")
        self.assertFalse(self.window.set_topmost(True))
        self.assertFalse(self.pinned())
        self.window.pid = None
        self.assertFalse(self.window.resize(True))
        self.assertFalse(self.window.set_topmost(True))
