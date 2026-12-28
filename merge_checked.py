"""Запустить перед some_update_old.py. Выбрать Проверенные.xlsx и копию Карты.xlsx."""

import os
import random
import re
import shutil
import tempfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from openpyxl import load_workbook
from openpyxl.comments import Comment


OUTPUT = Path(__file__).resolve().parent / "input_data" / "Проверенные.xlsx"


def choose_files():
    from tkinter import Tk, filedialog

    root = Tk()
    root.withdraw()
    try:
        paths = []
        for title in ("1 из 2. Выберите Проверенные.xlsx", "2 из 2. Выберите копию Карты.xlsx"):
            selected = filedialog.askopenfilename(
                parent=root, title=title, filetypes=[("Книга Excel", "*.xlsx")],
                initialdir=paths[0].parent if paths else None,
            )
            if not selected:
                return None
            paths.append(Path(selected))
        return paths
    finally:
        root.destroy()


def columns(header, required, filename):
    names = [str(value).strip() for value in header]
    for name in required:
        if names.count(name) != 1:
            raise ValueError(f"В файле {filename} проверьте столбец «{name}».")
    return [names.index(name) for name in required]


def card_key(value):
    # Не отбрасываем начальные нули, год, суффикс и /1.
    if value is None:
        return ""
    text = "".join(str(value).upper().split())
    return re.sub("[–—‑]", "-", text)


def read_cards(path):
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = book.worksheets[0].iter_rows(values_only=True)
        number, = columns(next(rows, ()), ["№ МК"], path.name)
        cards = defaultdict(list)
        for i, row in enumerate(rows, 2):
            key = card_key(row[number])
            if key:
                cards[key].append(i)
        if not cards:
            raise ValueError("В выбранной книге операторов нет номеров карт.")
        return cards
    finally:
        book.close()


def pump_id(value):
    text = "" if value is None else str(value).strip()
    if not text:
        return 0
    if re.fullmatch(r"\d+(?:[.,]0+)?", text):
        return int(re.split("[.,]", text)[0])
    return None  # Неизвестные непустые значения и формулы сохраняем.


def save_result(book, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.with_name("~$" + output.name).exists():
        raise PermissionError("Закройте итоговый файл в Excel.")
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        ready = Path(temp) / "result.xlsx"
        book.save(ready)
        with ZipFile(ready) as archive:
            if archive.testzip() is not None:
                raise BadZipFile("Не удалось проверить сохранённую книгу.")
        if output.exists():
            # Старый скрипт ищет *Проверенные*.xls* только в самом input_data.
            backup = output.parent / "Резерв" / f"Проверенные_{datetime.now():%Y%m%d_%H%M%S_%f}.xlsx"
            backup.parent.mkdir(exist_ok=True)
            shutil.copy2(output, backup)
            print("Предыдущая версия:", backup)
        os.replace(ready, output)


def merge_checked(checked_path, cards_path, output=OUTPUT):
    checked_path, cards_path, output = map(Path, (checked_path, cards_path, output))
    if cards_path.resolve() in (checked_path.resolve(), output.resolve()):
        raise ValueError("Выберите отдельную книгу Карты.xlsx с отметками операторов.")
    cards = read_cards(cards_path)
    book = load_workbook(checked_path)
    try:
        sheet = book.worksheets[0]
        rows = sheet.iter_rows()
        number, pump, _ = columns(
            [cell.value for cell in next(rows, ())], ["№ МК", "ИД ПУМП", "Сотрудник"], checked_path.name
        )
        matches = defaultdict(list)
        used = set()
        for row in rows:
            key = card_key(row[number].value)
            cell = row[pump]
            value = pump_id(cell.value)
            if value is not None and 100000 <= value <= 999999:
                used.add(value)
            if key in cards:
                matches[key].append(cell)

        added = existing = 0
        missing, ambiguous = [], []
        for key, positions in cards.items():
            cells = matches[key]
            if len(cells) != 1:
                (missing if not cells else ambiguous).extend(positions)
                continue
            cell = cells[0]
            if pump_id(cell.value) != 0:
                existing += 1
                continue
            if len(used) >= 900000:
                raise ValueError("Не осталось свободных шестизначных номеров.")
            value = random.randint(100000, 999999)
            while value in used:
                value = 100000 if value == 999999 else value + 1
            used.add(value)
            cell.value = value
            cell.comment = Comment("Технический номер только для HTML. Не является ИД из КИС.", "merge_checked")
            added += 1

        if not added and not existing:
            raise ValueError("Ни одного однозначного совпадения. Проверьте выбор файлов и период.")
        if added or checked_path.resolve() != output.resolve():
            save_result(book, output)

        print(f"Уникальных карт операторов: {len(cards)}. Совпало: {added + existing}.")
        print(f"Добавлено технических ИД: {added}. Уже с ИД: {existing}.")
        if missing:
            print("Не найдены в Проверенных. Строки в Картах:", *missing)
        if ambiguous:
            print("Несколько совпадений, пропущены. Строки в Картах:", *ambiguous)
        print("Файл для some_update_old.py:", output)
    finally:
        book.close()


if __name__ == "__main__":
    try:
        files = choose_files()
        if files:
            merge_checked(*files)
    except Exception as error:
        print(f"Сборка остановлена. {error}\nНе запускайте отчёт по предыдущему результату.")
        raise SystemExit(1)
