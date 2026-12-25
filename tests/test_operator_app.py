"""Запуск из корня: python -m unittest discover -s tests -p test_operator_app.py"""
from __future__ import annotations

import json
import multiprocessing as mp
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from openpyxl import Workbook, load_workbook

from operator_app.journal import (
    HEADERS, FILENAME, JournalError, Settings, confirm, load_settings, locked, read_journal,
)

DAY = "2024-12-24"


def writer(settings, idx, barrier):
    barrier.wait(timeout=45)
    cards = ["000200", *[f"0{idx}{j:04d}-24-Х" for j in range(30)]]
    confirm(settings, f"Оператор {idx}", "Хирургия", DAY, cards)


class StorageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "общая папка" / FILENAME
        staff = {f"Оператор {i}": ("Хирургия", "Терапия") for i in range(1, 6)}
        self.cfg = Settings(False, self.path, staff)

    def save(self, *cards, day=DAY, dep="Хирургия", **kwargs):
        return confirm(self.cfg, "Оператор 1", dep, day, list(cards), **kwargs)

    def test_external_config_does_not_create_book(self):
        config = self.root / "settings.json"
        data = {"mode": "shared", "shared_folder": str(self.path.parent),
                "operators": [{"name": "Иванова", "departments": ["Хирургия"]}]}
        config.write_text(json.dumps(data, ensure_ascii=False), "utf-8-sig")
        cfg = load_settings(config)
        self.assertEqual(cfg.path, self.path)
        self.assertFalse(self.path.parent.exists())
        with self.assertRaises(JournalError):
            confirm(cfg, "Иванова", "Терапия", DAY, ["001"])
        self.assertFalse(self.path.exists())
        data["shared_folder"] = ""
        config.write_text(json.dumps(data))
        with self.assertRaises(JournalError):
            load_settings(config)
        data["mode"] = "test"
        config.write_text(json.dumps(data))
        self.assertEqual(load_settings(config).path, self.root / "Тестовые данные" / FILENAME)

    def test_number_text_and_dates(self):
        self.save("000004", "097123-24-х")
        book = load_workbook(self.path)
        self.assertEqual(tuple(c.value for c in book.active[1]), HEADERS)
        self.assertEqual(book.active['A2'].value, '000004')
        self.assertEqual(book.active['A2'].data_type, 's')
        self.assertEqual(book.active['A3'].value, '097123-24-Х')
        self.assertIsInstance(book.active['E3'].value, datetime)
        self.assertEqual(book.active['C2'].value.date().isoformat(), DAY)
        self.assertEqual(book.active['D2'].value, "Оператор 1")
        book.close()

    def test_conflict_idempotence_and_dates(self):
        self.save("000011", "000012")
        result = self.save("000011", "000013", "000013")
        self.assertEqual(result, {"added": 1, "duplicates": 2})
        before = self.path.read_bytes()
        self.assertEqual(0, self.save("000011")["added"])
        with self.assertRaises(JournalError):
            self.save("999991", "000011", dep="Терапия")
        self.assertEqual(self.path.read_bytes(), before)
        self.save("000011", day="2024-12-23")
        self.assertEqual(len(read_journal(self.path)), 4)

    def test_failure_leaves_original_intact(self):
        self.save("333")
        before = self.path.read_bytes()
        with patch("operator_app.journal.os.replace", side_effect=PermissionError):
            with self.assertRaises(JournalError):
                self.save("444")
        self.assertEqual(before, self.path.read_bytes())
        self.assertFalse(list(self.path.parent.glob("*.tmp")))
        with locked(self.path):
            with self.assertRaises(JournalError):
                self.save("555", timeout=.1)
        self.assertEqual(before, self.path.read_bytes())
        self.save("444")
        self.assertEqual(2, len(read_journal(self.path)))

    def test_malformed_book_not_overwritten(self):
        self.path.parent.mkdir()
        self.path.write_bytes(b"not a workbook")
        with self.assertRaises(JournalError):
            self.save("666")
        self.assertEqual(self.path.read_bytes(), b"not a workbook")
        wb = Workbook()
        wb.active.append(["Другой заголовок"])
        wb.save(self.path)
        before = self.path.read_bytes()
        with self.assertRaises(JournalError):
            self.save("777")
        self.assertEqual(before, self.path.read_bytes())

    def test_reject_invalid(self):
        for value in ("", " ", "=SUM(1)", "+123", "<b>42</b>", "слово", "1"*56, None):
            with self.assertRaises(JournalError):
                self.save(value)
        with self.assertRaises(JournalError):
            self.save("123", day="2099-12-30")
        self.assertFalse(self.path.exists())

    def test_five_processes_start_together(self):
        ctx = mp.get_context("spawn")
        barrier = ctx.Barrier(5)
        tasks = [ctx.Process(target=writer, args=(self.cfg, n, barrier)) for n in range(1, 6)]
        for task in tasks:
            task.start()
        for task in tasks:
            task.join(70)
            self.assertEqual(task.exitcode, 0)
        rows = read_journal(self.path)
        self.assertEqual(len(rows), 151)
        self.assertEqual(len({r[0] for r in rows}), 151)
        self.assertEqual({r[3] for r in rows}, set(self.cfg.staff))


class ReportTests(unittest.TestCase):
    setUp = StorageTests.setUp
    save = StorageTests.save

    def test_report_and_legacy(self):
        import pandas as pd
        from merge_app import COLUMNS, CONFIRMED, merge
        from some_update import _confirmed_rows
        from utils import generate_html_report

        # Вторая карта впервые появляется у оператора. Последняя строка старой таблицы значима.
        self.save("000011", "000012")
        self.save("000013", day="2024-11-30")
        self.save("000014", day="2024-12-25")
        folder, out = self.root / "КИС", self.root / "Проверенные.xlsx"
        folder.mkdir()
        legacy = [["000011", "Хирургия", "Врач", "Тип", DAY, 0],
                  ["000020", "Хирургия", "", "", DAY, 0],
                  ["000021", "Хирургия", "", "", DAY, 10]]
        pd.DataFrame(legacy, columns=COLUMNS).to_excel(folder / "отделение.xlsx", index=False)
        self.assertEqual(merge(out, legacy_dir=folder), (3, 0))
        self.assertEqual(merge(out, journal=self.path, legacy_dir=folder, as_of=date(2024, 12, 25)), (4, 2))
        frame = pd.read_excel(out, dtype={"№ МК":object})
        self.assertIn(CONFIRMED, frame)
        approved = _confirmed_rows(frame, COLUMNS).fillna('')
        self.assertEqual(set(approved["№ МК"]), {"000011", "000012", "000021"})
        self.assertEqual(approved.loc[approved["№ МК"] == "000011", "Сотрудник"].iloc[0], "Врач")
        self.assertEqual(approved.loc[approved["№ МК"] == "000012", "ИД ПУМП"].iloc[0], "")
        self.assertNotIn("Оператор", frame)
        checked = approved.rename(columns={"Дата окончания":"Дата выбытия"})
        checked["Дата выбытия"] = "24.12.2024"
        report = self.root / "result.html"
        generate_html_report([], {}, checked.drop(columns=["ИД ПУМП"]).to_dict("records"), {}, output_path=report)
        text = report.read_text("utf-8")
        self.assertIn("000012", text)
        self.assertNotIn("000020", text)
        self.assertNotIn("Оператор 1", text)

    def test_period_boundary(self):
        from merge_app import report_period, merge
        self.assertEqual(report_period(date(2025, 1, 1)), (date(2024, 12, 1), date(2024, 12, 31)))
        self.assertEqual(report_period(date(2024, 3, 1))[1], date(2024, 2, 29))
        self.save("111", day="2024-12-31")
        self.save("222", day="2025-01-01")
        out = self.root / "Проверенные.xlsx"
        self.assertEqual(merge(out, journal=self.path, as_of=date(2025, 1, 1)), (1, 1))
        self.assertEqual(load_workbook(out).active["A2"].value, "111")
        self.assertEqual(merge(out, journal=self.path, as_of=date(2025, 1, 2)), (1, 1))
        self.assertEqual(load_workbook(out).active["A2"].value, "222")

if __name__ == "__main__":
    unittest.main()
