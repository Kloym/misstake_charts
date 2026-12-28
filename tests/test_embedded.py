"""Выбор общей конфигурации для автономной сборки. Без доступа к рабочей сети."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from operator_app.desktop import config_source
from operator_app.journal import JournalError, load_settings, check_assignment


class EmbeddedSettingsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.local = self.root / "У оператора"
        self.local.mkdir()
        bundle = self.root / "bundle"
        self.default = bundle / "operator_app" / "defaults" / "settings.path"
        self.default.parent.mkdir(parents=True)
        self.config = self.root / "Общие настройки.json"
        self.default.write_text(str(self.config), encoding="utf-8")
        for mock in (patch("operator_app.desktop.base_dir", return_value=self.local),
                     patch.object(sys, "frozen", True, create=True),
                     patch.object(sys, "_MEIPASS", str(bundle), create=True)):
            mock.start()
            self.addCleanup(mock.stop)

    def test_only_exe_uses_live_settings(self):
        data = {"mode": "shared", "shared_folder": str(self.root / "Книги"),
                "operators": [{"name": "Тест", "departments": ["Хирургия"]}]}
        self.config.write_text(json.dumps(data), encoding="utf-8")
        settings = load_settings(config_source())
        self.assertEqual(self.default, settings.link)
        self.assertFalse(settings.test)
        check_assignment(settings, "Тест")
        data["operators"][0]["departments"] = ["Терапия"]
        self.config.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(JournalError):
            check_assignment(settings, "Тест")

    def test_local_precedence_and_no_silent_fallback(self):
        local = self.local / "settings.json"
        local.write_text("invalid", encoding="utf-8")
        self.assertEqual(local, config_source())
        link = self.local / "settings.path"
        link.write_text("invalid", encoding="utf-8")
        self.assertEqual(link, config_source())
        with self.assertRaises(JournalError):
            load_settings(config_source())

    def test_unavailable_network_stops_startup(self):
        with self.assertRaises(JournalError):
            load_settings(config_source())

    def test_unfrozen_source_ignores_bundle(self):
        with patch.object(sys, "frozen", False):
            self.assertEqual(self.local / "settings.json", config_source())


class EmbeddedWindowTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "Тест окна Windows")
    def test_requests_from_worker_pin_and_restore_the_qt_window(self):
        import ctypes
        import os
        from concurrent.futures import ThreadPoolExecutor
        from ctypes import wintypes as wt
        from time import monotonic
        try:
            from PySide6.QtWidgets import QApplication, QWidget
        except ImportError:
            self.skipTest("Установите зависимости сборки с PySide6")
        from operator_app.desktop import AppWindow
        from operator_app.embedded import WindowCommands

        app = QApplication.instance() or QApplication(["Картотека"])
        view = QWidget()
        self.addCleanup(view.close)
        view.setGeometry(100, 100, 1140, 658)
        native = AppWindow()
        native.pid = os.getpid()
        commands = WindowCommands(view, native)
        hwnd = wt.HWND(int(view.winId()))
        original = view.geometry()

        def apply(method, state):
            with ThreadPoolExecutor(max_workers=1) as pool:
                result = pool.submit(method, state)
                until = monotonic() + 4
                while not result.done() and monotonic() < until:
                    app.processEvents()
                self.assertTrue(result.result(timeout=1))
                self.assertEqual(state, bool(ctypes.windll.user32.GetWindowLongW(hwnd, -20) & 8))

        apply(commands.resize, True)
        self.assertEqual(386, view.width())
        self.assertEqual(original.right(), view.geometry().right())
        apply(commands.set_topmost, True)
        apply(commands.resize, False)
        self.assertEqual(original, view.geometry())
