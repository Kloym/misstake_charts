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
SETTINGS_LINK = "settings.path"
MSK = timezone(timedelta(hours=3))


class JournalError(Exception):
    """Сообщение, которое можно показать пользователю."""


@dataclass(frozen=True)
class Settings:
    test: bool
    path: Path
    staff: dict[str, tuple[str, ...]]
    link: Path | None = None


def _text(value, label):
    if (not isinstance(value, str) or not value.strip() or len(value) > 160
            or not value.isprintable() or value.strip()[0] in "=+-@" or any(c in value for c in "<>")):
        raise JournalError(f"Недопустимое значение «{label}». Проверьте настройки или исходную книгу.")
    return value.strip()


def settings_source(folder: Path) -> Path:
    """Явная привязка важнее старого локального файла, в том числе при сбое сети."""
    link = folder / SETTINGS_LINK
    try:
        link.lstat()
    except FileNotFoundError:
        return folder / "settings.json"
    except OSError as exc:
        raise JournalError("Не удалось проверить settings.path. Проверьте доступ к папке программы.") from exc
    return link


def _linked_config(link: Path) -> Path:
    try:
        value = link.read_text(encoding="utf-8-sig").strip()
    except (OSError, UnicodeError) as exc:
        raise JournalError("Ошибка чтения settings.path. Проверьте файл и кодировку UTF-8.") from exc
    if value.startswith('"') and value.endswith('"'):
        value = value[1:-1]
    path = Path(value)
    if (not path.is_absolute() or path.suffix.casefold() != ".json"
            or not value.isprintable() or '"' in value):
        raise JournalError("В settings.path укажите полный путь к общему settings.json одной строкой.")
    return path


def load_settings(config: Path) -> Settings:
    link = config if config.name.casefold() == SETTINGS_LINK else None
    if link is not None:
        config = _linked_config(link)
    try:
        data = json.loads(config.read_text(encoding="utf-8-sig"))
    except OSError as exc:
        if link is not None:
            raise JournalError("Общий settings.json недоступен. Проверьте сеть и путь в settings.path.") from exc
        raise JournalError("Не удалось прочитать settings.json. Проверьте путь к файлу.") from exc
    except ValueError as exc:
        raise JournalError("Проверьте синтаксис settings.json и кодировку UTF-8.") from exc
    if not isinstance(data, dict) or data.get("mode") not in ("test", "shared"):
        raise JournalError('В settings.json укажите mode "test" или "shared".')
    test = data["mode"] == "test"
    if link is not None and test:
        raise JournalError('В общем settings.json требуется режим "shared". Операция остановлена.')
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
    return Settings(test, folder / FILENAME, staff, link)


def check_assignment(settings: Settings, operator: str):
    """Перечитываем правила только при обращении к книге. Локальные черновики работают без сети."""
    if settings.link is None:
        return
    current = load_settings(settings.link)
    if (not isinstance(operator, str) or operator not in current.staff
            or current.path != settings.path or current.staff[operator] != settings.staff.get(operator)):
        raise JournalError("Общие настройки изменились. Перезапустите Картотеку. "
                           "Сохранённые черновики останутся на этом ПК.")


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


def _discharge_day(discharge):
    try:
        day = date.fromisoformat(discharge)
    except (TypeError, ValueError) as exc:
        raise JournalError("Укажите дату окончания.") from exc
    if day > datetime.now(MSK).date() or day.year < 1900:
        raise JournalError("Проверьте дату окончания. Будущая дата недопустима.")
    return day


def _validate(settings, operator, department, discharge, cards):
    if (not isinstance(operator, str) or operator not in settings.staff
            or department not in settings.staff[operator]):
        raise JournalError("Выберите оператора и одно из закреплённых за ним отделений.")
    day = _discharge_day(discharge)
    if not isinstance(cards, list) or not cards:
        raise JournalError("В черновике нет карт.")
    numbers = [card_number(x) for x in cards]
    return day, numbers


def _check_rows(rows, day, numbers, department):
    """Возвращаем только сведения о введённых номерах, без данных других сотрудников."""
    by_day = {}
    for saved, group, dt, _, _ in rows:
        key = number_key(saved)
        if dt == day:
            by_day.setdefault(key, set()).add(group)
    details = []
    for num in numbers:
        key = number_key(num)
        if key in by_day:
            if by_day[key] == {department}:
                details.append({"state": "skip", "note": "Уже в книге за эту дату. Повтор пропустим."})
            else:
                details.append({"state": "stop", "note": "Уже записана за эту дату в другом отделении."})
            continue
        by_day[key] = {department}
        details.append({"state": "ok", "note": ""})
    return {"details": details}


def _existing_rows(path, timeout):
    try:
        path.stat()
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise JournalError("Не удалось проверить книгу. Черновик остался в окне.") from exc
    with locked(path, timeout):
        book, rows = _read(path)
        book.close()
    return rows


def sent_departments(settings: Settings, operator, discharge):
    """Статус по книге на всех рабочих местах. Номера карт клиенту не передаются."""
    if not isinstance(operator, str) or operator not in settings.staff:
        raise JournalError("Выберите оператора из списка.")
    day = _discharge_day(discharge)
    sent = {dept for _, dept, dt, name, _ in _existing_rows(settings.path, timeout=3)
            if dt == day and name == operator}
    return [dept for dept in settings.staff[operator] if dept in sent]


def review(settings: Settings, operator, department, discharge, cards, *, timeout=45):
    day, numbers = _validate(settings, operator, department, discharge, cards)
    return _check_rows(_existing_rows(settings.path, timeout), day, numbers, department)


def confirm(settings: Settings, operator, department, discharge, cards, *, timeout=45,
            reviewed=None, profiles=None):
    day, numbers = _validate(settings, operator, department, discharge, cards)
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
            actual = _check_rows(rows, day, numbers, department)
            if reviewed is not None and actual != reviewed:
                raise JournalError("Результат сверки изменился. Откройте проверку повторно.")
            for number, item in zip(numbers, actual["details"]):
                if item["state"] == "stop":
                    raise JournalError(f"Карта {number}. {item['note']} Пачка не записана.")
            at = _now()
            receipts = []
            added = 0
            last = sheet.max_row
            for number, item in zip(numbers, actual["details"]):
                if item["state"] == "skip":
                    continue
                sheet.append([number, department, day, operator, at])
                receipts.append((number, department, day, operator, at))
                sheet.cell(last + added + 1, 3).number_format = "dd.mm.yyyy"
                sheet.cell(last + added + 1, 5).number_format = "dd.mm.yyyy hh:mm:ss"
                added += 1
            if added:
                sheet.auto_filter.ref = sheet.dimensions
                if profiles is not None:
                    profiles.remember(operator, receipts)
                save_atomic(book, path)
            return {"added": added, "duplicates": len(numbers) - added}
        finally:
            book.close()


def _now():
    stamp = datetime.now(MSK).replace(tzinfo=None)
    return stamp.replace(microsecond=stamp.microsecond // 1000 * 1000)


def own_rows(settings, profiles, operator):
    """Личные отправки ограничены подписью и локальными квитанциями профиля."""
    from operator_app.profile import row_id
    grants = profiles.owns(operator)
    if not grants:
        return []
    try:
        settings.path.stat()
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise JournalError("Не удалось открыть список. Проверьте подключение к общей папке.") from exc
    rows = read_journal(settings.path)
    result = []
    for row in sorted(reversed(rows), key=lambda r: r[4], reverse=True):
        num, department, day, name, stamp = row
        if operator == name and row_id(row) in grants:
            result.append({"id": row_id(row), "number": num, "department": department,
                           "day": day.isoformat(), "at": stamp.strftime("%d.%m.%Y %H:%M:%S")})
    return result


def change_own(settings, profiles, operator, identity, *, replacement=None):
    """Поиск по снимку внутри блокировки. Удаление никогда не адресуется номером строки из UI."""
    from operator_app.profile import row_id
    if not isinstance(identity, str) or identity not in profiles.owns(operator):
        raise JournalError("Изменить можно только свою отправку с этого рабочего места.")
    if replacement is not None:
        if not isinstance(replacement, dict):
            raise JournalError("Неверные данные для исправления.")
        group = replacement.get("department")
        day, numbers = _validate(settings, operator, group, replacement.get("day"), [replacement.get("number")])
        number = numbers[0]
    path = settings.path
    with locked(path):
        if path.with_name("~$" + path.name).exists():
            raise JournalError("Закройте книгу в Excel и повторите операцию.")
        book, rows = _read(path)
        try:
            matches = [i for i, row in enumerate(rows) if row[3] == operator and row_id(row) == identity]
            if len(matches) != 1:
                raise JournalError("Запись изменилась или уже удалена. Обновите список отправок.")
            index = matches[0]
            sheet = book.worksheets[0]
            physical = [i for i, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), 2)
                        if any(v is not None for v in row)][index]
            if replacement is None:
                sheet.delete_rows(physical)
            else:
                if (number, group, day) == rows[index][:3]:
                    raise JournalError("Ничего не изменилось.")
                if any(i != index and r[2] == day and number_key(r[0]) == number_key(number)
                       for i, r in enumerate(rows)):
                    raise JournalError("Этот номер уже записан за выбранную дату. Исправление отменено.")
                corrected = (number, group, day, operator, _now())
                for col, value in enumerate(corrected, 1):
                    sheet.cell(physical, col).value = value
                profiles.remember(operator, [corrected])
            sheet.auto_filter.ref = sheet.dimensions
            save_atomic(book, path)
            return {"changed": True}
        finally:
            book.close()
