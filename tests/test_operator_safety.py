"""Проверки на временных файлах. Тесты профиля используют настоящий Windows DPAPI."""
import http.client
import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from openpyxl import load_workbook

from operator_app.desktop import serve
from operator_app.journal import (
    HEADERS, JournalError, Settings, change_own, confirm, own_rows, read_journal, review, sent_departments,
)
from operator_app.profile import Profiles


A = "Оператор А"
B = "Оператор Б"
X = "Хирургия"
Y = "Терапия"
DAY = "2024-12-24"
CARD = "0042-24/1"
BATCH = dict(operator=A, department=X, day=DAY, cards=[CARD, "000700-24-СКП"])


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cfg = Settings(True, self.root / "shared" / "Карты.xlsx", {A: (X, Y), B: (X,)})
        self.path = self.cfg.path

    def test_review_is_read_only_and_rechecks_when_saving(self):
        report = review(self.cfg, A, X, DAY, [CARD, CARD, "8822-24-ДС"])
        self.assertEqual(["ok", "skip", "ok"], [x["state"] for x in report["details"]])
        self.assertFalse(self.path.parent.exists())
        confirm(self.cfg, B, X, DAY, [CARD])
        original = self.path.read_bytes()
        with self.assertRaisesRegex(JournalError, "изменился"):
            confirm(self.cfg, A, X, DAY, [CARD, CARD, "8822-24-ДС"], reviewed=report)
        self.assertEqual(original, self.path.read_bytes())
        conflict = review(self.cfg, A, Y, DAY, [CARD])
        self.assertEqual("stop", conflict["details"][0]["state"])
        self.assertNotIn(B, str(conflict))

    def test_sent_departments_by_operator_day_and_current_assignment(self):
        previous = "2024-12-23"
        self.assertEqual([], sent_departments(self.cfg, A, DAY))
        self.assertFalse(self.path.parent.exists())
        with self.assertRaises(JournalError):
            sent_departments(self.cfg, "Другой", DAY)
        with self.assertRaises(JournalError):
            sent_departments(self.cfg, A, "2024-02-31")
        confirm(self.cfg, A, Y, previous, [CARD])
        confirm(self.cfg, B, X, DAY, [CARD])
        confirm(self.cfg, A, X, DAY, [CARD])  # Чужой дубль не является отправкой А.
        self.assertEqual([], sent_departments(self.cfg, A, DAY))
        self.assertEqual([X], sent_departments(self.cfg, B, DAY))
        self.assertEqual([Y], sent_departments(self.cfg, A, previous))
        confirm(self.cfg, A, Y, DAY, ["0001", "0002"])
        confirm(self.cfg, A, X, DAY, ["0003"])
        self.assertEqual([X, Y], sent_departments(self.cfg, A, DAY))
        limited = Settings(True, self.path, {A: (X,)})
        self.assertEqual([X], sent_departments(limited, A, DAY))

    def test_invalid_assignment(self):
        with self.assertRaises(JournalError):
            review(self.cfg, B, Y, DAY, [CARD])
        self.assertFalse(self.path.exists())


@unittest.skipUnless(os.name == "nt", "Для защиты локальных файлов нужен Windows DPAPI")
class LocalProfileTests(unittest.TestCase):
    setUp = ReviewTests.setUp

    def profiles(self, pc="pc1"):
        return Profiles(self.cfg, self.root / pc)

    def test_resume_multiple_drafts_and_clear(self):
        state = {"split": True, "suffixes": {X: "/1", Y: "ДС"}, "drafts": [
            {"department": X, "day": DAY, "cards": [CARD]},
            {"department": Y, "day": DAY, "cards": ["5542-24-ДС"]},
            {"department": X, "day": "2024-12-23", "cards": ["00123-24-СКП"]}]}
        first = self.profiles()
        first.save(A, 0, state)
        self.assertFalse(self.path.parent.exists())
        file = next(first.root.glob("*.draft"))
        self.assertNotIn(CARD.encode(), file.read_bytes())
        restored = self.profiles().resume(A)
        for k, v in state.items():
            self.assertEqual(v, restored[k])
        self.assertEqual([], first.resume(B)["drafts"])
        self.assertEqual([], self.profiles("pc2").resume(A)["drafts"])
        self.profiles().save(A, restored["revision"], {"drafts": []})
        self.assertEqual([], first.resume(A)["drafts"])

    def test_second_window_cannot_overwrite(self):
        pc = self.profiles()
        pc.save(A, 0, {"drafts": [BATCH]})
        with self.assertRaisesRegex(JournalError, "другом окне"):
            self.profiles().save(A, 0, {"drafts": []})
        self.assertEqual(BATCH["cards"], pc.resume(A)["drafts"][0]["cards"])
        with self.assertRaises(JournalError):
            pc.save(A, 1, {"drafts": [dict(BATCH, cards=[CARD, CARD])]})
        self.assertEqual(1, pc.resume(A)["revision"])

    def test_lost_assignment_preserves_local_batch(self):
        pc = self.profiles()
        pc.save(A, 0, {"drafts": [BATCH]})
        limited = Profiles(Settings(True, self.path, {A: (Y,)}), self.root / "pc1")
        self.assertEqual([], limited.resume(A)["drafts"])
        limited.save(A, 1, {"drafts": []})
        self.assertEqual(BATCH["cards"], pc.resume(A)["drafts"][0]["cards"])

    def test_profile_failure_prevents_partial_save(self):
        pc = self.profiles()
        confirm(self.cfg, B, X, DAY, ["1001-24-С"], profiles=pc)
        before = self.path.read_bytes()
        with patch("operator_app.profile._protect", side_effect=JournalError("DPAPI")):
            with self.assertRaises(JournalError):
                confirm(self.cfg, A, X, DAY, [CARD], profiles=pc)
        self.assertEqual(before, self.path.read_bytes())

    def test_ownership_and_duplicate_do_not_grant_access(self):
        pc, remote = self.profiles(), self.profiles("pc2")
        confirm(self.cfg, A, X, DAY, [CARD], profiles=pc)
        identity = own_rows(self.cfg, pc, A)[0]["id"]
        confirm(self.cfg, A, X, DAY, [CARD], profiles=remote)
        confirm(self.cfg, B, X, DAY, [CARD], profiles=pc)
        confirm(self.cfg, A, X, DAY, ["003344-24-СКП"])  # Старая версия, квитанции нет.
        self.assertEqual([CARD], [r["number"] for r in own_rows(self.cfg, pc, A)])
        for profile, name in [(remote, A), (pc, B)]:
            self.assertEqual([], own_rows(self.cfg, profile, name))
            with self.assertRaises(JournalError):
                change_own(self.cfg, profile, name, identity)
        self.assertEqual(2, len(read_journal(self.path)))

    def test_change_all_fields_then_delete_after_row_shift(self):
        pc = self.profiles()
        confirm(self.cfg, A, X, DAY, BATCH["cards"], profiles=pc)
        old = {r["number"]:r["id"] for r in own_rows(self.cfg, pc, A)}
        change_own(self.cfg, pc, A, old[CARD])
        self.assertEqual([X], sent_departments(self.cfg, A, DAY))
        num = BATCH["cards"][1]
        change_own(self.cfg, pc, A, old[num], replacement={
            "number":"0007-24-ДС", "department":Y, "day":"2024-12-23"})
        self.assertEqual([], sent_departments(self.cfg, A, DAY))
        self.assertEqual([Y], sent_departments(self.cfg, A, "2024-12-23"))
        with self.assertRaisesRegex(JournalError, "изменилась"):
            change_own(self.cfg, pc, A, old[num])
        self.assertEqual(("0007-24-ДС", Y, date(2024, 12, 23), A), read_journal(self.path)[0][:4])
        book = load_workbook(self.path)
        self.assertEqual(HEADERS, tuple(c.value for c in book.active[1]))
        self.assertEqual("s", book.active["A2"].data_type)
        book.close()
        change_own(self.cfg, pc, A, own_rows(self.cfg, pc, A)[0]["id"])
        self.assertEqual([], read_journal(self.path))
        self.assertEqual([], sent_departments(self.cfg, A, "2024-12-23"))

    def test_change_rejects_duplicate_wrong_department_and_excel_lock(self):
        pc = self.profiles()
        confirm(self.cfg, A, X, DAY, [CARD], profiles=pc)
        confirm(self.cfg, B, X, DAY, ["0008-24-С"], profiles=pc)
        identity = own_rows(self.cfg, pc, A)[0]["id"]
        before = self.path.read_bytes()
        for number, dept in [("0008-24-С", Y), ("5555-24-С", "Чужое")]:
            with self.assertRaises(JournalError):
                change_own(self.cfg, pc, A, identity, replacement={
                    "number":number, "department":dept, "day":DAY})
        self.path.with_name("~$" + self.path.name).touch()
        with self.assertRaises(JournalError):
            change_own(self.cfg, pc, A, identity)
        self.assertEqual(before, self.path.read_bytes())

    def test_window_review_cancel_and_single_commit(self):
        with serve(self.cfg, profile_root=self.root / "pc1") as url:
            parts = urlsplit(url)

            def post(endpoint, data, status=200):
                conn = http.client.HTTPConnection(parts.netloc, timeout=5)
                try:
                    conn.request("POST", endpoint, json.dumps(data), {
                        "Origin": "http://" + parts.netloc,
                        "X-Session": parts.fragment, "Content-Type":"application/json"})
                    response = conn.getresponse()
                    result = json.loads(response.read())
                    self.assertEqual(status, response.status, str(result))
                    return result
                finally:
                    conn.close()

            post("/confirm", BATCH, 409)
            ticket = post("/review", BATCH)["ticket"]
            status = {"operator": A, "day": DAY}
            self.assertEqual({"departments": []}, post("/sent-departments", status))
            post("/cancel", {"ticket":ticket})
            post("/confirm", {"ticket":ticket}, 409)
            self.assertFalse(self.path.exists())
            ticket = post("/review", BATCH)["ticket"]
            post("/confirm", {"ticket":ticket, "cards":["123"]})
            post("/confirm", {"ticket":ticket}, 409)
            self.assertEqual(BATCH["cards"], [r[0] for r in read_journal(self.path)])
            self.assertEqual({"departments": [X]}, post("/sent-departments", status))
            row = post("/mine", {"operator":A})["rows"][0]
            post("/delete", {"operator":A, "id":row["id"]}, 409)
            post("/correct", {"operator":A, "id":row["id"], "confirmed":True}, 409)
            self.assertEqual(2, len(read_journal(self.path)))


if __name__ == "__main__":
    unittest.main()
