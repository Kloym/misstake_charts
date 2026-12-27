"""Один адрес настроек для разных рабочих мест и сборки «Проверенные»."""
import http.client
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from openpyxl import load_workbook

from operator_app.desktop import serve
from operator_app.journal import (
    FILENAME, JournalError, check_assignment, confirm, load_settings, settings_source,
)
from operator_app.profile import Profiles


class SharedSettingsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root / "operator_app"
        self.work.mkdir()
        self.config = self.root / "Общая папка" / "Настройки" / "settings.json"
        self.config.parent.mkdir(parents=True)
        self.folder = self.root / "Общая папка" / "Данные"
        self.data = {"mode": "shared", "shared_folder": str(self.folder),
                     "operators": [{"name": "Иванова", "departments": ["Хирургия"]}]}
        self.write_common()
        self.local = self.work / "settings.json"
        self.local.write_text(json.dumps({**self.data, "mode": "test"}), encoding="utf-8")
        self.link = self.work / "settings.path"
        self.link.write_text(f'"{self.config}"\n', encoding="utf-8-sig")

    def write_common(self):
        self.config.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")

    def load(self):
        return load_settings(settings_source(self.work))

    def test_existing_setup_without_link(self):
        self.link.unlink()
        self.assertTrue(self.load().test)

    def test_five_machines_follow_one_edit(self):
        machines = []
        for i in range(5):
            location = self.root / str(i)
            location.mkdir()
            (location / "settings.path").write_text(str(self.config), encoding="utf-8")
            machines.append(location)
        for pc in machines:
            cfg = load_settings(settings_source(pc))
            self.assertEqual(cfg.path, self.folder / FILENAME)
            self.assertEqual(cfg.staff, {"Иванова": ("Хирургия",)})
        self.data["operators"][0]["departments"].append("Терапия")
        self.data["operators"].append({"name": "Петрова", "departments": ["Кардиология"]})
        self.write_common()
        for pc in machines:
            staff = load_settings(settings_source(pc)).staff
            self.assertIn("Петрова", staff)
            self.assertIn("Терапия", staff["Иванова"])
        self.assertFalse(self.folder.exists())

    def test_bad_pointer_never_falls_back_to_test(self):
        for value in ("", "settings.json", "other.txt", str(self.config) + "\nmore",
                      str(self.config.with_suffix(".txt")), str(self.root / "missing.json")):
            with self.subTest(value=value), self.assertRaises(JournalError):
                self.link.write_text(value, encoding="utf-8")
                self.load()

    def test_remote_errors_stop_operations(self):
        self.assertFalse(self.load().test)
        self.config.unlink()
        with self.assertRaisesRegex(JournalError, "недоступен"):
            self.load()
        self.config.write_text("{", encoding="utf-8")
        with self.assertRaisesRegex(JournalError, "синтаксис"):
            self.load()
        self.data["mode"] = "test"
        self.write_common()
        with self.assertRaisesRegex(JournalError, "shared"):
            self.load()
        self.assertFalse(self.folder.exists())

    def test_active_window_rechecks_assignment(self):
        opened = self.load()
        self.data["operators"].append({"name": "Петрова", "departments": ["Терапия"]})
        self.write_common()
        check_assignment(opened, "Иванова")
        self.data["shared_folder"] = str(self.root / "Другая книга")
        self.write_common()
        with self.assertRaisesRegex(JournalError, "Перезапустите"):
            check_assignment(opened, "Иванова")
        self.data["shared_folder"] = str(self.folder)
        self.data["operators"].pop(0)
        self.write_common()
        with self.assertRaisesRegex(JournalError, "Перезапустите"):
            check_assignment(opened, "Иванова")

    def test_merge_uses_link_and_never_uses_legacy_on_network_failure(self):
        import merge_app
        cfg = self.load()
        confirm(cfg, "Иванова", "Хирургия", "2024-12-24", ["0042-24/1"])
        output = self.root / "Проверенные.xlsx"
        args = ["--as-of", "2024-12-25", "--no-pause", "--output", str(output)]
        with patch.object(merge_app, "ROOT", self.root), redirect_stdout(StringIO()):
            self.assertEqual(merge_app.main(args), 0)
            book = load_workbook(output)
            self.assertEqual(book.active["A2"].value, "0042-24/1")
            book.close()
            before = output.read_bytes()
            self.config.unlink()
            self.assertEqual(merge_app.main(args), 1)
            self.assertEqual(before, output.read_bytes())

    @unittest.skipUnless(os.name == "nt", "Личные черновики используют Windows DPAPI")
    def test_change_between_review_and_commit_keeps_draft(self):
        cfg = self.load()
        pc = self.root / "профиль"
        batch = dict(operator="Иванова", department="Хирургия", day="2024-12-24", cards=["0042-24/1"])
        with serve(cfg, profile_root=pc) as url:
            parts = urlsplit(url)

            def post(endpoint, data, status=200):
                conn = http.client.HTTPConnection(parts.netloc, timeout=5)
                try:
                    conn.request("POST", endpoint, json.dumps(data), {
                        "Origin": "http://" + parts.netloc, "X-Session": parts.fragment,
                        "Content-Type": "application/json"})
                    response = conn.getresponse()
                    result = json.loads(response.read())
                    self.assertEqual(status, response.status, str(result))
                    return result
                finally:
                    conn.close()

            ticket = post("/review", batch)["ticket"]
            self.config.unlink()
            post("/drafts", {"operator": "Иванова", "revision": 0, "state": {"drafts": [batch]}})
            post("/review", batch, 409)
            self.data["operators"][0]["departments"] = ["Терапия"]
            self.write_common()
            result = post("/confirm", {"ticket": ticket}, 409)
            self.assertIn("Перезапустите", result["error"])
            self.assertFalse(cfg.path.exists())
            self.assertEqual(Profiles(cfg, pc).resume("Иванова")["drafts"][0]["cards"], batch["cards"])


if __name__ == "__main__":
    unittest.main()
