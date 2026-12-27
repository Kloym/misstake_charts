"""Сборка «Проверенные.xlsx» из подтверждений и прежних выгрузок КИС."""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from operator_app.journal import (
    MSK, SETTINGS_LINK, JournalError, load_settings, number_key, read_journal, save_atomic, settings_source,
)

COLUMNS = ["№ МК", "Отделение", "Сотрудник", "Тип пациента", "Дата окончания", "ИД ПУМП"]
CONFIRMED = "Подтверждено оператором"
RESULT = "Проверенные.xlsx"
ROOT = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent


def report_period(as_of):
    end = as_of - timedelta(days=1)
    return end.replace(day=1), end


def _date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip().split(" ")[0]
    for pattern in ("%d.%m.%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


def _files(folder, output, journal):
    for path in sorted(folder.iterdir()):
        if path.name.startswith(("~$", ".")) or path.suffix.lower() not in (".xlsx", ".xls", ".xlsm"):
            continue
        if path.name.lower() == RESULT.lower() or path.resolve() == output.resolve():
            continue
        if journal and path.resolve() == journal.resolve():
            continue
        if path.is_file():
            yield path


def legacy_rows(folder, output, journal):
    for path in _files(folder, output, journal):
        frame = pd.read_excel(path, dtype=object, keep_default_na=False)
        frame.columns = frame.columns.astype(str).str.strip()
        if frame.empty:
            continue
        if CONFIRMED in frame:
            raise JournalError(f"{path.name} уже является результатом сборки. Уберите его из исходной папки.")
        missing = [c for c in COLUMNS if c not in frame.columns]
        if missing:
            raise JournalError(f"{path.name}: отсутствуют столбцы {', '.join(missing)}.")
        # Удаляем только явные итоги. Последняя строка может быть настоящей картой.
        for values in frame[COLUMNS].itertuples(index=False, name=None):
            num = str(values[0]).strip()
            if not num or num.casefold().startswith(("количество", "итого", "всего")):
                continue
            yield [num, *values[1:]]


def write_report(rows, output, with_marker):
    book = Workbook()
    sheet = book.active
    sheet.title = "Проверенные"
    sheet.freeze_panes = "B2"
    sheet.append(COLUMNS + ([CONFIRMED] if with_marker else []))
    for col, cell in enumerate(sheet[1], 1):
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="443B61")
        sheet.column_dimensions[get_column_letter(col)].width = (24, 50, 34, 24, 24, 22, 32)[col-1]
    for i, row in enumerate(rows, 2):
        for j, value in enumerate(row, 1):
            cell = sheet.cell(i, j, value)
            if isinstance(value, str):
                cell.data_type = "s"
            if isinstance(value, date):
                cell.number_format = "dd.mm.yyyy"
    sheet.auto_filter.ref = sheet.dimensions
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        save_atomic(book, output)
    finally:
        book.close()


def merge(output: Path, *, journal=None, legacy_dir=None, as_of=None):
    if journal and journal.resolve() == output.resolve():
        raise JournalError("Исходную книгу нельзя использовать как итоговую.")
    if not journal and not legacy_dir:
        raise JournalError("Не выбран источник карт.")
    start, end = report_period(as_of or datetime.now(MSK).date())
    approved = {}
    if journal:
        for num, dept, day, _operator, _at in read_journal(journal):
            if start <= day <= end:
                key = (number_key(num), day)
                if key in approved and approved[key][1] != dept:
                    raise JournalError("Одна карта за одну дату указана в разных отделениях.")
                approved[key] = [num, dept, "", "", day, "", "Да"]
    merged = []
    if legacy_dir:
        for row in legacy_rows(legacy_dir, output, journal):
            if not journal:
                merged.append(row)
                continue
            day = _date(row[4])
            if day is None:
                raise JournalError("В старой выгрузке есть строка без корректной даты окончания.")
            if not start <= day <= end:
                continue
            key = number_key(row[0]), day
            if key in approved:
                # Поля врача и типа пациента берём только из КИС, ИД не придумываем.
                manual = approved[key]
                for pos in (2, 3, 5):
                    if not manual[pos] or str(manual[pos]) in ("0", "0.0"):
                        manual[pos] = row[pos]
            else:
                merged.append([*row, ""])
    merged.extend(approved.values())
    if not merged and not journal:
        raise JournalError("Не найдены карты для объединения. Прежний результат не изменён.")
    if journal:
        merged.sort(key=lambda r: _date(r[4]))
    write_report(merged, output, bool(journal))
    return len(merged), len(approved)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--settings", type=Path, help="Путь к settings.json или к файлу settings.path")
    parser.add_argument("--journal", type=Path, help="Прямой путь к Карты.xlsx")
    parser.add_argument("--legacy-dir", type=Path, help="Отдельная папка с исходными выгрузками КИС")
    parser.add_argument("--legacy-only", action="store_true", help="Только прежние выгрузки")
    parser.add_argument("--as-of", type=date.fromisoformat, help="Дата запуска ГГГГ-ММ-ДД")
    parser.add_argument("--output", type=Path, help="Путь к результату .xlsx")
    parser.add_argument("--no-pause", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.legacy_only and (args.settings or args.journal):
            raise JournalError("В режиме --legacy-only нельзя указывать журнал.")
        if args.journal and args.settings:
            raise JournalError("Используйте либо --settings, либо --journal.")
        if args.journal and not args.output:
            raise JournalError("При прямом выборе книги укажите --output для результата.")
        journal = args.journal
        if not journal and not args.legacy_only:
            settings = args.settings or settings_source(ROOT / "operator_app")
            if args.settings or settings.name == SETTINGS_LINK or settings.is_file():
                config = load_settings(settings)
                if not config.test:
                    journal = config.path
                elif args.settings:
                    if not args.output or args.output.resolve() == (ROOT / "input_data" / RESULT).resolve():
                        raise JournalError("Для тестового режима укажите отдельный --output вне рабочего отчёта.")
                    journal = config.path
        legacy = args.legacy_dir or (None if journal else Path.cwd())
        output = args.output or (ROOT / "input_data" / RESULT if journal else Path.cwd() / RESULT)
        if output.suffix.lower() != ".xlsx":
            raise JournalError("Итоговый файл должен иметь расширение .xlsx.")
        if journal:
            start, end = report_period(args.as_of or datetime.now(MSK).date())
            print(f"Период по дате окончания с {start:%d.%m.%Y} по {end:%d.%m.%Y}")
        else:
            print("Прежний режим. Читаю таблицы КИС из", legacy)
        count, approved = merge(output, journal=journal, legacy_dir=legacy, as_of=args.as_of)
        print(f"Строк в результате — {count}. Подтверждено вручную — {approved}.")
        print("Создан файл", output)
        if not count:
            print("Внимание! В журнале нет подтверждений за выбранный период.")
        return 0
    except Exception as exc:
        print(f"Сборка остановлена. Не используйте прежний файл для нового отчёта.\n{exc}")
        return 1
    finally:
        if not args.no_pause and sys.stdin is not None and sys.stdin.isatty():
            input("Нажмите Enter для выхода…")


if __name__ == "__main__":
    sys.exit(main())
