"""Одна общая книга для всех операторов. Никаких записей при запуске."""
from __future__ import annotations

import io
import json
import os
import re
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HEADERS = ("№ МК", "Отделение", "Дата окончания", "Оператор", "Дата и время проверки")
FILENAME = "Карты.xlsx"
MSK = timezone(timedelta(hours=3))


class JournalError(Exception):
    """Сообщение, которое можно показать пользователю."""


@dataclass(frozen=True)
class Settings:
    test: bool
    path: Path
    staff: dict[str, tuple[str, ...]]


def _text(value, label):
    if (not isinstance(value, str) or not value.strip() or len(value) > 160
            or not value.isprintable() or value.strip()[0] in "=+-@" or any(c in value for c in "<>")):
        raise JournalError(f"Недопустимое значение «{label}». Проверьте настройки или исходную книгу.")
    return value.strip()


def load_settings(config: Path) -> Settings:
    try:
        data = json.loads(config.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise JournalError("Не удалось прочитать settings.json рядом с программой. Проверьте файл и кодировку UTF-8.") from exc
    if not isinstance(data, dict) or data.get("mode") not in ("test", "shared"):
        raise JournalError('В settings.json укажите mode "test" или "shared".')
    test = data["mode"] == "test"
    if test:
        folder = config.parent / "Тестовые данные"
    else:
        raw = data.get("shared_folder")
        if not isinstance(raw, str) or not raw.strip() or not Path(raw.strip()).is_absolute():
            raise JournalError("Для общего режима нужен полный путь shared_folder. Локальная подмена отключена.")
        folder = Path(raw.strip())
    staff = {}
    if not isinstance(data.get("operators"), list) or not data["operators"]:
        raise JournalError("В settings.json нет операторов.")
    for item in data["operators"]:
        if not isinstance(item, dict):
            raise JournalError("Проверьте список операторов в settings.json.")
        name = _text(item.get("name"), "Оператор")
        groups = item.get("departments")
        if not isinstance(groups, list) or not groups:
            raise JournalError(f"Для {name} не указаны отделения.")
        groups = tuple(_text(x, "Отделение") for x in groups)
        if name.casefold() in {s.casefold() for s in staff} or len(set(map(str.casefold, groups))) != len(groups):
            raise JournalError("В settings.json повторяется оператор или его отделение.")
        staff[name] = groups
    return Settings(test, folder / FILENAME, staff)


def card_number(value):
    """Сохраняем ведущие нули, буквенную часть и разделители."""
    if not isinstance(value, str):
        raise JournalError("Введите номер медкарты текстом.")
    text = value.strip().upper()
    if (not 1 <= len(text) <= 55 or not re.fullmatch(r"[0-9A-ZА-ЯЁ][0-9A-ZА-ЯЁ ./_\-–]*", text)
            or not re.search("[0-9]", text)):
        raise JournalError("Проверьте номер МК. Допустимы цифры, буквы, пробел, точка, дефис, / и _.")
    return text


def number_key(value):
    return "".join(str(value).upper().split()).replace("–", "-")


@contextmanager
def _exclusive(lock_path, timeout):
    """Блокировка на файловом сервере действует до закрытия дескриптора, даже после сбоя."""
    limit = time.monotonic() + timeout
    if os.name == "nt":
        import ctypes as ct
        from ctypes import wintypes as wt
        kernel = ct.WinDLL("kernel32", use_last_error=True)
        create = kernel.CreateFileW
        create.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ct.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE]
        create.restype = wt.HANDLE
        kernel.CloseHandle.argtypes = [wt.HANDLE]
        while True:
            # GENERIC_WRITE, без совместного доступа, OPEN_ALWAYS, DELETE_ON_CLOSE.
            handle = create(str(lock_path), 0x40000000, 0, None, 4, 0x04000000, None)
            if handle != wt.HANDLE(-1).value:
                break
            code = ct.get_last_error()
            if code not in (5, 32, 33):
                raise ct.WinError(code)
            if time.monotonic() >= limit:
                raise JournalError("Папка занята или нет прав на запись. Повторите подтверждение.")
            time.sleep(0.13)
        try:
            yield
        finally:
            kernel.CloseHandle(handle)
    else:
        import fcntl
        with lock_path.open("a+b") as lock:
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= limit:
                        raise JournalError("Книга занята другим оператором. Повторите подтверждение.")
                    time.sleep(.13)
            yield


@contextmanager
def locked(path, timeout=45):
    try:
        with _exclusive(path.with_name("." + path.name + ".lock"), timeout):
            yield
    except PermissionError as exc:
        raise JournalError("Закройте книгу в Excel и проверьте права на изменение файлов в папке.") from exc
    except OSError as exc:
        raise JournalError("Папка недоступна или прервана запись. Проверьте связь и повторите операцию.") from exc


def _empty():
    book = Workbook()
    sheet = book.active
    sheet.title = "Карты"
    sheet.freeze_panes = "B2"
    sheet.append(HEADERS)
    for col, width in enumerate([24, 50, 22, 32, 31], 1):
        sheet.column_dimensions[get_column_letter(col)].width = width
        cell = sheet.cell(1, col)
        cell.font = Font(name="Calibri", bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="443B61")
        cell.alignment = Alignment(vertical="center")
    sheet.row_dimensions[1].height = 25
    return book


def _read(path, create=False):
    try:
        content = path.read_bytes()
    except FileNotFoundError:
        if create:
            return _empty(), []
        raise JournalError("Файл с подтверждениями не найден.")
    try:
        book = load_workbook(io.BytesIO(content), data_only=False)
        sheet = book.worksheets[0]
        if len(book.worksheets) != 1 or tuple(c.value for c in sheet[1]) != HEADERS:
            raise JournalError("Неожиданные столбцы или листы в книге. Автоматическая запись остановлена.")
        rows = []
        for i, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), 2):
            if all(x is None for x in row):
                continue
            num, dept, day, op, at = row
            if isinstance(day, datetime):
                day = day.date()
            if not isinstance(day, date) or not isinstance(at, datetime):
                raise JournalError(f"Проверьте дату в строке {i} книги. Файл не изменён.")
            rows.append((card_number(num), _text(dept, HEADERS[1]), day, _text(op, HEADERS[3]), at))
        return book, rows
    except JournalError:
        raise
    except Exception as exc:
        raise JournalError("Книга повреждена или имеет другой формат. Перезапись отменена.") from exc


def read_journal(path):
    with locked(path):
        book, rows = _read(path)
        book.close()
        return rows


def save_atomic(book, path):
    """Пишем в той же папке. До успешной проверки ZIP старая книга остаётся на месте."""
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".cards-", suffix=".tmp", delete=False) as out:
            tmp = Path(out.name)
            book.save(out)
            out.flush()
            os.fsync(out.fileno())
        with ZipFile(tmp) as archive:
            if archive.testzip() is not None:
                raise BadZipFile()
        os.replace(tmp, path)
    except BadZipFile as exc:
        raise JournalError("Не удалось проверить сохранённую книгу. Повторите запись.") from exc
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


def confirm(settings: Settings, operator, department, discharge, cards, *, timeout=45):
    if (not isinstance(operator, str) or operator not in settings.staff
            or department not in settings.staff[operator]):
        raise JournalError("Выберите оператора и одно из закреплённых за ним отделений.")
    try:
        day = date.fromisoformat(discharge)
    except (TypeError, ValueError) as exc:
        raise JournalError("Укажите дату окончания.") from exc
    if day > datetime.now(MSK).date() or day.year < 1900:
        raise JournalError("Проверьте дату окончания. Будущая дата недопустима.")
    if not isinstance(cards, list) or not cards:
        raise JournalError("В черновике нет карт.")
    numbers = [card_number(x) for x in cards]
    path = settings.path
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise JournalError("Не удалось создать или открыть папку. Проверьте путь и права.") from exc

    with locked(path, timeout):
        if path.with_name("~$" + path.name).exists():
            raise JournalError("Книга открыта в Excel. Закройте её и повторите подтверждение.")
        book, rows = _read(path, create=True)
        try:
            sheet = book.worksheets[0]
            seen = {number_key(n): d for n, d, dt, _, _ in rows if dt == day}
            at = datetime.now(MSK).replace(tzinfo=None, microsecond=0)
            added = 0
            last = sheet.max_row
            for number in numbers:
                key = number_key(number)
                if key in seen:
                    if seen[key] != department:
                        raise JournalError(f"Карта {number} за эту дату уже относится к другому отделению. Проверьте весь список.")
                    continue
                sheet.append([number, department, day, operator, at])
                sheet.cell(last + added + 1, 3).number_format = "dd.mm.yyyy"
                sheet.cell(last + added + 1, 5).number_format = "dd.mm.yyyy hh:mm:ss"
                seen[key] = department
                added += 1
            if added:
                sheet.auto_filter.ref = sheet.dimensions
                save_atomic(book, path)
            return {"added": added, "duplicates": len(numbers) - added}
        finally:
            book.close()
