"""Личные данные окна. Файлы располагаются вне общей папки, в профиле Windows."""
from __future__ import annotations

import ctypes as ct
from ctypes import wintypes as wt
import hashlib
import json
import os
from pathlib import Path
import tempfile
from datetime import datetime

from operator_app.journal import JournalError, MSK, _validate, locked, number_key


def _digest(obj):
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(raw).hexdigest()


def row_id(row):
    # Все пять полей входят в снимок. Сдвиг строк в Excel не меняет его.
    return _digest(list(row))


class _Blob(ct.Structure):
    _fields_ = [("length", wt.DWORD), ("data", ct.POINTER(ct.c_ubyte))]


def _protect(data: bytes, decrypt=False):
    """DPAPI текущего пользователя. При ошибке открытый текст на диск не пишется."""
    if os.name != "nt":
        raise JournalError("Личные черновики используют профиль Windows.")
    crypt = ct.WinDLL("crypt32", use_last_error=True)
    func = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    func.argtypes = [ct.POINTER(_Blob), ct.c_void_p, ct.c_void_p, ct.c_void_p,
                     ct.c_void_p, wt.DWORD, ct.POINTER(_Blob)]
    func.restype = wt.BOOL
    buf = (ct.c_ubyte * len(data)).from_buffer_copy(data)
    plain, result = _Blob(len(data), buf), _Blob()
    if not func(ct.byref(plain), None, None, None, None, 1, ct.byref(result)):
        raise JournalError("Windows не удалось открыть или защитить локальные данные. Проверьте профиль пользователя.")
    try:
        return ct.string_at(result.data, result.length)
    finally:
        free = ct.windll.kernel32.LocalFree
        free.argtypes, free.restype = [ct.c_void_p], ct.c_void_p
        free(result.data)


def _write(path, value):
    data = _protect(json.dumps(value, ensure_ascii=False).encode())
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
            tmp = Path(out.name)
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, path)
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)


class Profiles:
    def __init__(self, settings, root=None):
        self.settings = settings
        workspace = _digest([settings.test, os.path.normcase(os.path.abspath(settings.path))])
        base = Path(root) if root is not None else Path(os.environ["LOCALAPPDATA"]) / "Kartoteka"
        self.root = base / workspace
        self.root.mkdir(parents=True, exist_ok=True)

    def _file(self, operator, kind):
        if not isinstance(operator, str) or operator not in self.settings.staff:
            raise JournalError("Выберите оператора из списка.")
        return self.root / (_digest(operator) + "." + kind)

    @staticmethod
    def _load(path, default):
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            return default
        try:
            return json.loads(_protect(raw, decrypt=True))
        except (ValueError, UnicodeError) as exc:
            raise JournalError("Локальная копия повреждена. Исходный файл сохранён.") from exc

    def _check(self, operator, state):
        if not isinstance(state, dict) or not isinstance(state.get("drafts"), list):
            raise JournalError("Неверный формат локальных черновиков.")
        prefs = state.get("suffixes", {})
        allowed = self.settings.staff[operator]
        if (not isinstance(prefs, dict) or
                any(k not in allowed or v not in ("С", "СКП", "ДС", "/1") for k, v in prefs.items())):
            raise JournalError("Проверьте выбранное окончание и отделение.")
        unique, drafts = set(), []
        for batch in state["drafts"]:
            if not isinstance(batch, dict):
                raise JournalError("Некорректный черновик.")
            department = batch.get("department")
            day, numbers = _validate(self.settings, operator, department, batch.get("day"), batch.get("cards"))
            if (department, day) in unique or len(set(map(number_key, numbers))) != len(numbers):
                raise JournalError("Обнаружен повтор в черновике. Изменения не сохранены.")
            unique.add((department, day))
            drafts.append({"department": department, "day": day.isoformat(), "cards": numbers})
        return {"drafts": drafts, "split": state.get("split") is True, "suffixes": prefs}

    def resume(self, operator):
        path = self._file(operator, "draft")
        original = self._load(path, {"drafts": [], "revision": 0})
        return self._public(operator, original)

    def _public(self, operator, original):
        allowed = self.settings.staff[operator]
        return {**original, "drafts": [b for b in original["drafts"] if b["department"] in allowed],
                "suffixes": {k:v for k,v in original.get("suffixes", {}).items() if k in allowed}}

    def save(self, operator, revision, state):
        path = self._file(operator, "draft")
        checked = self._check(operator, state)
        with locked(path, 5):
            current = self._load(path, {"drafts": [], "revision": 0})
            if revision != current["revision"]:
                raise JournalError("Черновики изменены в другом окне. Не закрывайте окно, пока не сверите изменения.")
            # Смена закрепления не уничтожает черновики ранее доступных отделений.
            checked["drafts"].extend(b for b in current["drafts"] if b["department"] not in self.settings.staff[operator])
            checked["revision"] = revision + 1
            checked["at"] = datetime.now(MSK).strftime("%d.%m.%Y %H:%M")
            _write(path, checked)
            return {"revision": revision + 1, "at": checked["at"]}

    def owns(self, operator):
        return set(self._load(self._file(operator, "receipts"), []))

    def remember(self, operator, rows):
        path = self._file(operator, "receipts")
        with locked(path, 5):
            identities = self.owns(operator)
            identities.update(row_id(row) for row in rows)
            _write(path, sorted(identities))
