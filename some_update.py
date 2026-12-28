import glob
import os
import re
import time
import traceback
from collections import defaultdict
from datetime import datetime, timedelta
from operator import itemgetter

import pandas as pd

from utils import ANESTHESIA_DICT, DIFFICULT_DEPARTMENTS, debug_print, generate_html_report


REANIMATION_CODES = frozenset({
    '056029', '56029', '083010', '083020', '083030', '083040', '083050',
    '183010', '183020', '183030', '183040', '183050', '83010', '83020', '83030', '83040', '83050',
})


class _ReferenceIndex:
    """Номера строк в исходном порядке, без копирования таблицы для каждой ИБ."""

    def __init__(self, frame, mes_column, diagnosis_column):
        self.frame = frame
        self.by_mes = defaultdict(list)
        self.by_pair = defaultdict(list)
        for pos, (mes, diagnosis) in enumerate(zip(frame[mes_column], frame[diagnosis_column])):
            self.by_mes[mes].append(pos)
            self.by_pair[mes, diagnosis].append(pos)

    def match(self, mes, diagnoses):
        # Как у isin: точный, базовый и универсальные коды равноправны.
        # При нескольких совпадениях первое правило определяется порядком CSV.
        return sorted(
            pos
            for diagnosis in dict.fromkeys(diagnoses)
            for pos in self.by_pair.get((mes, diagnosis), ())
        )

    def rows_for_mes(self, mes):
        return self.frame.take(self.by_mes.get(mes, []))


class _MscritIndex(_ReferenceIndex):
    def __init__(self, frame):
        super().__init__(frame, 'Код медицинской услуги', 'Код диагноза')
        self.operations = frame['Код хирургической операции'].to_numpy()
        self._fallback = {}

    def first_operations(self, positions):
        """Для каждого кода операции нужно первое подходящее правило."""
        first = {}
        for pos in positions:
            first.setdefault(self.operations[pos], pos)
        return first

    def operations_for_mes(self, mes):
        # Поиск без диагноза нужен лишь при отсутствии точного совпадения.
        if mes not in self._fallback:
            self._fallback[mes] = self.first_operations(self.by_mes.get(mes, ()))
        return self._fallback[mes]


def _index_msmkbe(frame):
    return _ReferenceIndex(frame, 'Код медицинской услуги', 'Код диагноза (шифр по МКБ-10)')


def _index_reeskp(frame):
    return _ReferenceIndex(frame, 'Код услуги', 'код диагноза')


# --- ФУНКЦИИ ГЕНЕРАЦИИ ПОДСКАЗОК ПО РАЗНЫМ СПРАВОЧНИКАМ ---

def _get_hints_for_msmkbe(mes_code, ref_msmkbe):
    mes_code_str = str(mes_code).strip()
    valid = ref_msmkbe.rows_for_mes(mes_code_str)
    if valid.empty:
        return "<span class='no-hint'>В справочнике базовых диагнозов нет вариантов для этого МЭС.</span>"
    unique_mkb = valid['Код диагноза (шифр по МКБ-10)'].dropna().unique()
    hints = [f"<li><b>Допустимый диагноз:</b> <span class='hl-diag'>{mkb}</span></li>" for mkb in unique_mkb[:15]]
    return f'<details class="hint-details"><summary>💡 Показать допустимые диагнозы ({len(unique_mkb)})</summary><div class="hint-content"><ul>{"".join(hints)}</ul></div></details>'

def _get_hints_for_reeskp(mes_code, ref_reeskp):
    mes_code_str = str(mes_code).strip()
    valid = ref_reeskp.rows_for_mes(mes_code_str)
    if valid.empty:
        return "<span class='no-hint'>В справочнике СКП нет вариантов для этого МЭС.</span>"
    unique_mkb = valid['код диагноза'].dropna().unique()
    hints = [f"<li><b>Допустимый диагноз (СКП):</b> <span class='hl-diag'>{mkb}</span></li>" for mkb in unique_mkb[:15]]
    return f'<details class="hint-details"><summary>💡 Показать допустимые диагнозы СКП ({len(unique_mkb)})</summary><div class="hint-content"><ul>{"".join(hints)}</ul></div></details>'

def _get_hints_for_mscrit(mes_code, ref_mscrit, search_mkbs=None):
    mes_code_str = str(mes_code).strip()
    valid_mes = ref_mscrit.rows_for_mes(mes_code_str)
    
    if valid_mes.empty:
        return "<span class='no-hint'>Для этого МЭС операции в справочнике не предусмотрены.</span>"
        
    if search_mkbs:
        valid_mkb = valid_mes[valid_mes['Код диагноза'].isin(search_mkbs)]
        if not valid_mkb.empty:
            unique_ops = valid_mkb['Код хирургической операции'].drop_duplicates().head(15)
            hints = []
            for oper in unique_ops:
                oper_display = "A00.00 (Любая операция)" if oper == 'A00.00' else oper
                hints.append(f"<li><b>Допустимая операция:</b> <span class='hl-oper'>{oper_display}</span></li>")
            return f'<details class="hint-details"><summary>💡 Показать допустимые операции для диагноза ({len(unique_ops)})</summary><div class="hint-content"><ul>{"".join(hints)}</ul></div></details>'

    unique_combos = valid_mes[['Код диагноза', 'Код хирургической операции']].drop_duplicates().head(15)
    hints = []
    for _, row in unique_combos.iterrows():
        diag = row['Код диагноза']
        oper = row['Код хирургической операции']
        oper_display = "A00.00 (Любая операция)" if oper == 'A00.00' else oper
        hints.append(f"<li><b>Диагноз:</b> <span class='hl-diag'>{diag}</span> | <b>Операция:</b> <span class='hl-oper'>{oper_display}</span></li>")
    return f'<details class="hint-details"><summary>💡 Показать правильные связки операций ({len(unique_combos)})</summary><div class="hint-content"><ul>{"".join(hints)}</ul></div></details>'

# --- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ---

def _as_records(group):
    # Сохраняем возможность вызывать проверки отдельно с DataFrame.
    return group.to_dict('records') if isinstance(group, pd.DataFrame) else group


def _unique_rows(rows, *columns):
    """Аналог drop_duplicates(keep='first') для небольшой группы движений."""
    if len(rows) < 2:
        return rows
    unique = {}
    for row in rows:
        key = tuple(None if pd.isna(row[col]) else row[col] for col in columns)
        unique.setdefault(key, row)
    return list(unique.values())


def _date_columns(row):
    col_in = next((c for c in ('Дата начала', 'Дата поступления_mov') if c in row), 'Дата поступления')
    col_out = next((c for c in ('Дата окончания', 'Дата выбытия_mov') if c in row), 'Дата выбытия')
    return col_in, col_out


def _sort_movements(rows, col_in, col_out):
    if len(rows) < 2:
        return rows
    if col_out in rows[0] and col_in in rows[0]:
        # В обычной выгрузке Excel обе даты уже прочитаны как Timestamp.
        if all(isinstance(r[col_out], pd.Timestamp) and isinstance(r[col_in], pd.Timestamp) for r in rows):
            return sorted(rows, key=itemgetter(col_out, col_in))
        # Строковые и пропущенные даты обрабатываем как раньше, в пределах группы.
        keys = pd.DataFrame([(r[col_out], r[col_in]) for r in rows], columns=['out', 'in'])
        keys['out'] = pd.to_datetime(keys['out'], dayfirst=True, errors='coerce')
        order = keys.sort_values(['out', 'in']).index
    else:
        column = col_in if col_in in rows[0] else 'МЭС. Код'
        order = pd.Series([r[column] for r in rows]).sort_values().index
    return [rows[i] for i in order]


def _get_doc(item):
    if isinstance(item, pd.DataFrame):
        if 'Врач' in item.columns:
            val = str(item['Врач'].iloc[0])
        elif 'Сотрудник' in item.columns:
            val = str(item['Сотрудник'].iloc[0])
        else:
            val = 'Не указан'
    else:
        val = str(item.get('Врач', item.get('Сотрудник', 'Не указан')))
    
    if val.lower() == 'nan' or val.strip() == '':
        return 'Не указан'
    return val.strip()

def load_and_merge_data(mov_path, disch_path, op_path):
    df_mov = pd.read_excel(mov_path)
    df_disch = pd.read_excel(disch_path)
    df_op = pd.read_excel(op_path)
    
    if 'Код' in df_mov.columns and 'Код прерывания госпитализации' not in df_mov.columns:
        df_mov.rename(columns={'Код': 'Код прерывания госпитализации'}, inplace=True)

    if 'Дата перевода/выписки' in df_mov.columns and 'Дата выбытия' not in df_mov.columns:
        df_mov.rename(columns={'Дата перевода/выписки': 'Дата выбытия'}, inplace=True)
    elif 'Дата перевода/выбытия' in df_mov.columns and 'Дата выбытия' not in df_mov.columns:
        df_mov.rename(columns={'Дата перевода/выбытия': 'Дата выбытия'}, inplace=True)
        
    df_mov['ИБ_clean'] = df_mov['Номер ИБ'].astype(str).str.replace(r'\.0$', '', regex=True).str.replace(r'-\d{4}', '', regex=True).str.strip()
    df_disch['ИБ_clean'] = df_disch['ИБ. Номер'].astype(str).str.replace(r'\.0$', '', regex=True).str.replace(r'-\d{4}', '', regex=True).str.strip()
    df_op['ИБ_clean'] = df_op['ИБ. Номер'].astype(str).str.replace(r'\.0$', '', regex=True).str.replace(r'-\d{4}', '', regex=True).str.strip()
    
    df_patients = pd.merge(df_mov, df_disch, on='ИБ_clean', how='inner', suffixes=('_mov', '_disch'))
    df_full = pd.merge(df_patients, df_op, on='ИБ_clean', how='left', suffixes=('', '_op'))
    
    if 'МЭС. Код' in df_full.columns:
        df_full['МЭС. Код'] = df_full['МЭС. Код'].astype(str).apply(
            lambda x: x.split('.')[0].strip().lstrip('0') if x.startswith('0') else x.split('.')[0].strip()
        )
    
    return df_full

def check_consistent_mes_per_dept(group, ib_num):
    errors = []
    
    group = _as_records(group)
    unique_movs = _unique_rows(group, 'МЭС. Код', 'Отделение', 'Дата поступления')
    if len(unique_movs) < 2:
        return errors
    sorted_group = _sort_movements(unique_movs, *_date_columns(group[0]))

    final_dept = None
    final_mes = None
    
    for row in reversed(sorted_group):
        dept = str(row.get('Отделение', '')).strip()
        dept_lower = dept.lower()
        
        if 'реанимац' in dept_lower or 'орит' in dept_lower or 'оар' in dept_lower:
            continue
            
        final_dept = dept
        final_mes = str(row.get('МЭС. Код', '')).split('.')[0].strip()
        break 

    if final_dept and final_mes:
        wrong_moves = []
        last_error_doc = "Неизвестно"
        
        for idx, row in enumerate(sorted_group):
            dept = str(row.get('Отделение', '')).strip()
            
            if dept == final_dept:
                current_mes = str(row.get('МЭС. Код', '')).split('.')[0].strip()

                if current_mes != final_mes:
                    mov_num = idx + 1 
                    wrong_moves.append(f"в <b>{mov_num}-м</b> движении (указан {current_mes})")
                    last_error_doc = _get_doc(row)

        if wrong_moves:
            moves_str = ", ".join(wrong_moves)
            errors.append(f"META::{final_dept}::{last_error_doc}::ИБ {ib_num}: Расхождение МЭС: {moves_str}. На промежуточных этапах коды должны строго соответствовать выписному МЭСу <b>{final_mes}</b> для финального отделения ({final_dept}).")
            
    return list(dict.fromkeys(errors))

def _check_mscrit_operation_rules(op_row, mscrit_req, ib_num, canal, is_skp, mes_code=""):
    errors = []

    if str(mes_code).strip() != '200513':
        op_code = str(op_row.get('Код_op', op_row.get('Код', ''))).strip()
        op_type = str(op_row.get('Основная/сопутст', op_row.get('Основная/сопутствующая', ''))).strip()
            
        req_main = mscrit_req['Обязательность отметки операции как основной']
        if req_main == 1 and op_type != 'Основная':
            errors.append(f"ИБ {ib_num}: Статус операции: в данной связке операция <b>{op_code}</b> обязана быть 'Основной', а у вас указана '<b>{op_type}</b>'.")

        anesthesia_name = str(op_row.get('Анестезия', '')).strip()

        if anesthesia_name.lower() not in ['nan', 'none', '']:
            req_anesth = mscrit_req['Код типа анестезии']
            actual_anesth_val = ANESTHESIA_DICT.get(anesthesia_name)
            
            if actual_anesth_val is None:
                errors.append(f"ИБ {ib_num}: Тип анестезии: указана неизвестная анестезия <b>'{anesthesia_name}'</b>. Проверьте опечатку.")
            elif req_anesth == 1 and actual_anesth_val != 1:
                errors.append(f"ИБ {ib_num}: Тип анестезии: для этой операции обязательна анестезия <b>Общая</b>, но у вас указана <b>'{anesthesia_name}'</b> (Это местная).")
                
    return errors

def _check_interruption_code(group, ib_num):
    errors = []
    group = _as_records(group)
    if not group or 'Код прерывания госпитализации' not in group[0]:
        return errors

    patient_type = str(group[0].get('ПУМП. Тип пациента', 'UNKNOWN')).strip().upper()
    SPECIAL_PROJECT_MES = ['200531', '79550', '79018', '200627', '79008', '66213', '66212', '200031', '200510', '66275', '200625', '200626', '200664', '200667', '72044', '200088', '72039', '76951', '82031', '82044', '82045', '82055', '200665', '200711']

    unique_movs = _unique_rows(group, 'МЭС. Код', 'Код прерывания госпитализации')
    sorted_group = _sort_movements(unique_movs, *_date_columns(group[0]))

    if len(sorted_group) > 1:
        for idx in range(len(sorted_group) - 1):
            current_row = sorted_group[idx]
            code = str(current_row['Код прерывания госпитализации']).split('.')[0].strip().upper()
            row_dept = str(current_row.get('Отделение', '')).strip()
            row_doc = _get_doc(current_row)
            dept_lower = row_dept.lower()
            
            if 'дневной стационар' in dept_lower:
                continue
                
            if code != '7':
                display_code = "ПУСТО" if code == 'NAN' else code
                errors.append(f"META::{row_dept}::{row_doc}::ИБ {ib_num}: Множественные переводы: промежуточные коды прерывания должны быть строго '<b>7</b>', а в выписке №{idx+1} указано '<b>{display_code}</b>'.")

    last_row_index = len(sorted_group) - 1
    
    for current_idx, row in enumerate(sorted_group):
        row_dept = str(row.get('Отделение', '')).strip()
        row_doc = _get_doc(row)
        mes_code = str(row['МЭС. Код']).split('.')[0].strip()
        code = str(row['Код прерывания госпитализации']).split('.')[0].strip().upper()

        display_code = "ПУСТО" if code == 'NAN' else code
        mes_clean = mes_code.lstrip('0') if mes_code.startswith('0') else mes_code
        is_special = mes_code in SPECIAL_PROJECT_MES or mes_clean in SPECIAL_PROJECT_MES

        is_last_row = (current_idx == last_row_index)
        if not is_last_row and code == '7':
            continue

        if is_special:
            if patient_type not in ['ЗЛ', 'ИН', 'ИНОГОРОДНИЙ', 'НР', 'НИЛ']:
                errors.append(f"META::{row_dept}::{row_doc}::ИБ {ib_num}: Недопустимый МЭС: спецпроект <b>{mes_code}</b> разрешен только для 'ЗЛ', 'ИН' и 'НИЛ' (у вас '<b>{patient_type}</b>').")

            if mes_code.startswith('200'):
                if patient_type == 'НИЛ' and code in ['S', 'С', 'C']:
                    errors.append(f"META::{row_dept}::{row_doc}::ИБ {ib_num}: Код прерывания: для МЭС ВМП спецпроекта (<b>{mes_code}</b>) пациенту 'НИЛ' нельзя ставить '<b>{display_code}</b>'.")
                elif patient_type in ['ЗЛ', 'НР'] and code not in ['S', 'С', 'C']:
                    errors.append(f"META::{row_dept}::{row_doc}::ИБ {ib_num}: Код прерывания: для МЭС ВМП спецпроекта (<b>{mes_code}</b>) у пациента 'ЗЛ' должен быть '<b>S</b>', а указано '<b>{display_code}</b>'.")
                elif patient_type in ['ИН', 'ИНОГОРОДНИЙ'] and code not in ['V', 'В']:
                    errors.append(f"META::{row_dept}::{row_doc}::ИБ {ib_num}: Код прерывания: для МЭС ВМП спецпроекта (<b>{mes_code}</b>) у пациента 'ИН' должен быть '<b>V</b>', а указано '<b>{display_code}</b>'.")
            else:
                if patient_type == 'НИЛ' and code in ['S', 'С', 'C']:
                    errors.append(f"META::{row_dept}::{row_doc}::ИБ {ib_num}: Код прерывания: для спецпроекта (МЭС <b>{mes_code}</b>) пациенту 'НИЛ' нельзя ставить '<b>{display_code}</b>'.")
                elif patient_type in ['ЗЛ', 'НР'] and code not in ['S', 'С', 'C']:
                    errors.append(f"META::{row_dept}::{row_doc}::ИБ {ib_num}: Код прерывания: для спецпроекта (МЭС <b>{mes_code}</b>) у пациента 'ЗЛ' должен быть '<b>S</b>', а указано '<b>{display_code}</b>'.")

        elif mes_code.startswith('200'):
            if patient_type == 'НИЛ':
                errors.append(f"META::{row_dept}::{row_doc}::ИБ {ib_num}: Недопустимый МЭС: пациентам 'НИЛ' запрещено выставлять МЭС ВМП (<b>{mes_code}</b>).")
            elif patient_type not in ['ЗЛ', 'ИН', 'ИНОГОРОДНИЙ', 'НР']:
                errors.append(f"META::{row_dept}::{row_doc}::ИБ {ib_num}: Недопустимый МЭС: МЭС <b>{mes_code}</b> разрешен только для 'ЗЛ' и 'ИН' (у вас '<b>{patient_type}</b>').")
            else:
                if code not in ['V', 'В']:
                    errors.append(f"META::{row_dept}::{row_doc}::ИБ {ib_num}: Код прерывания: для МЭС ВМП (<b>{mes_code}</b>) код должен быть '<b>V</b>', а указано '<b>{display_code}</b>'.")
                
    return list(dict.fromkeys(errors))

def _check_department_rules(unique_movs, ib_num):
    if isinstance(unique_movs, pd.DataFrame):
        unique_movs = _unique_rows(_as_records(unique_movs), 'МЭС. Код', 'Отделение')
    errors = []
    reanimation_target_codes = ['056029', '56029']

    for row in unique_movs:
        mes_code = str(row.get('МЭС. Код', '')).split('.')[0].strip()
        row_dept = str(row.get('Отделение', '')).strip()
        row_doc = _get_doc(row)
        dept_lower = row_dept.lower()

        is_diag_or_np = any(kw in dept_lower for kw in ['коечное отделение нп', 'диагностическ', 'отделение неотложной помощи'])
        is_mes_84_95 = mes_code.startswith(('95', '095', '84', '084'))

        if is_mes_84_95 and not is_diag_or_np:
            errors.append(f"META::{row_dept}::{row_doc}::ИБ {ib_num}: Ошибка отделения: МЭС <b>{mes_code}</b> допустим только в Коечном отделении НП или диагностическом (у вас '<b>{row_dept}</b>').")
        elif is_diag_or_np and not is_mes_84_95:
            errors.append(f"META::{row_dept}::{row_doc}::ИБ {ib_num}: Ошибка МЭС: в '<b>{row_dept}</b>' разрешены только МЭС, начинающиеся на 84 или 95 (у вас указан '<b>{mes_code}</b>').")

        elif mes_code.startswith('183'):
            if 'новорожден' not in dept_lower:
                errors.append(f"META::{row_dept}::{row_doc}::ИБ {ib_num}: Ошибка отделения: МЭС <b>{mes_code}</b> допустим только в Отделении реанимации для новорожденных (у вас '<b>{row_dept}</b>').")

        elif mes_code.startswith(('83', '083')) or mes_code in reanimation_target_codes:
            if 'реанимац' not in dept_lower:
                errors.append(f"META::{row_dept}::{row_doc}::ИБ {ib_num}: Ошибка отделения: МЭС <b>{mes_code}</b> допустим только в отделениях реанимации (у вас '<b>{row_dept}</b>').")

    return list(dict.fromkeys(errors))

def _check_missing_operation_and_samotek(group, mscrit_match, ib_num, mes_code, mkb_code, canal, department, ref_mscrit, search_mkbs, doctor):
    errors = []

    if str(canal).strip().lower() in ['самотек', 'самотёк', '103 поликлиника']:
        samotek_col = 'Допустимость госпитализации "самотёк"'
        samotek_val = 1
        if samotek_col in ref_mscrit.frame.columns:
            # Только для самотёка выбираем наиболее точное из уже допустимых совпадений.
            # При равном приоритете min сохраняет порядок строк справочника.
            priority = {mkb_code.partition('.')[0]: 1, mkb_code: 0}
            diagnoses = ref_mscrit.frame['Код диагноза']
            rule_pos = min(mscrit_match, key=lambda pos: priority.get(diagnoses.iat[pos], 2))
            val = ref_mscrit.frame[samotek_col].iat[rule_pos]
            samotek_val = int(val) if pd.notna(val) else 1
            
        if samotek_val == 0:
            errors.append(f"META::{department}::{doctor}::ИБ {ib_num}: Ошибка канала поступления: госпитализация 'самотёк' невозможна под МЭС <b>{mes_code}</b> и диагноз <b>{mkb_code}</b>.")

    if str(mes_code).strip() == '200513':
        return errors

    if not any(ref_mscrit.operations[pos] == 'A00.00' for pos in mscrit_match):
        rows = [r for r in group if pd.notna(r['Код прерывания госпитализации'])]
        sorted_g = _sort_movements(rows, 'Дата поступления', 'Дата выбытия')
        last_c = str(sorted_g[-1]['Код прерывания госпитализации']).split('.')[0].strip() if sorted_g else 'NAN'

        EXEMPT_9_CODES = ['068030', '068050', '068090', '068180', '073110', '073150', '073180', '079002', '079010', '079020', '079040', '079060', '079061', '079070', '079080', '079090', '079100', '079110', '079120', '079122', '079300', '079320', '079330', '082001', '082003', '082024', '085008', '085051', '085060', '085081', '086010']

        if mes_code.zfill(6) in EXEMPT_9_CODES and last_c == '9':
            pass 
        else:
            error_msg = f"META::{department}::{doctor}::ИБ {ib_num}: Ошибка: для МЭС <b>{mes_code}</b> и диагноза <b>{mkb_code}</b> обязательна хирургическая операция, но она отсутствует."
            if department in DIFFICULT_DEPARTMENTS:
                hint_html = _get_hints_for_mscrit(mes_code, ref_mscrit, search_mkbs)
                error_msg += f"<div class='hint-wrapper'>{hint_html}</div>"
            errors.append(error_msg)
            
    return errors

# --- ПРОВЕРКА ОПЕРАЦИЙ ---

def _validate_operations_and_diagnoses(
    group, ref_mscrit, ref_msmkbe, ref_reeskp, mes_code, mkb_code, search_mkbs, mscrit_match,
    ib_num, department, canal, is_skp, has_diag_error, diag_error_msg, patient_type, doctor,
):
    errors = []
    performed_ops = []
    seen = set()
    
    for row in group:
        op_code = str(row.get('Код_op', row.get('Код', row.get('Код операции', '')))).strip()
        op_type = str(row.get('Основная/сопутст', row.get('Основная/сопутствующая', ''))).strip()
        anesth = str(row.get('Анестезия', '')).strip()
        
        if op_code.lower() in ['nan', '', 'none']:
            continue
            
        sig = (op_code, op_type, anesth)
        if sig not in seen:
            seen.add(sig)
            performed_ops.append(row)
            
    if performed_ops:
        rules = ref_mscrit.first_operations(mscrit_match)
        valid_candidates = []

        if 'A00.00' in rules:
            valid_candidates = [(row, rules['A00.00']) for row in performed_ops]
        else:
            for row in performed_ops:
                op_code = str(row.get('Код_op', row.get('Код', ''))).strip()
                if op_code in rules:
                    valid_candidates.append((row, rules[op_code]))

            # Переходим к поиску без диагноза только когда нет ни одного точного совпадения.
            if not valid_candidates:
                fallback = ref_mscrit.operations_for_mes(mes_code)
                for row in performed_ops:
                    op_code = str(row.get('Код_op', row.get('Код', ''))).strip()
                    if op_code in fallback:
                        valid_candidates.append((row, fallback[op_code]))

        if not valid_candidates:
            op_codes_str = ", ".join(sorted(list(set([str(r.get('Код_op', r.get('Код', ''))).strip() for r in performed_ops]))))
            if has_diag_error:
                error_msg = f"META::{department}::{doctor}::ИБ {ib_num}: 🚨 <b style='color:var(--error-border);'>ДВОЙНАЯ ОШИБКА:</b> Базовая проверка диагноза ({diag_error_msg}), И ни одна из операций (<b>{op_codes_str}</b>) не подходит."
            else:
                error_msg = f"META::{department}::{doctor}::ИБ {ib_num}: Ошибка операции: ни одна из проведенных операций (<b>{op_codes_str}</b>) не предусмотрена справочником mscrit для МЭС <b>{mes_code}</b> и диагноза <b>{mkb_code}</b>."
                
            if department in DIFFICULT_DEPARTMENTS:
                hint_html = _get_hints_for_mscrit(mes_code, ref_mscrit, search_mkbs)
                error_msg += f"<div class='hint-wrapper'>{hint_html}</div>"
            errors.append(error_msg)
        else:
            if has_diag_error:
                error_msg = f"META::{department}::{doctor}::ИБ {ib_num}: Базовая проверка диагноза: {diag_error_msg}."
                if department in DIFFICULT_DEPARTMENTS:
                    if patient_type == 'НИЛ':
                        hint_html = _get_hints_for_msmkbe(mes_code, ref_msmkbe)
                    else:
                        hint_html = _get_hints_for_reeskp(mes_code, ref_reeskp) if is_skp else _get_hints_for_mscrit(mes_code, ref_mscrit)
                    error_msg += f"<div class='hint-wrapper'>{hint_html}</div>"
                errors.append(error_msg)
                
            perfect_match_found = False
            candidate_errors = []
            
            for row, pos in valid_candidates:
                mscrit_req = ref_mscrit.frame.iloc[pos]
                op_errs = _check_mscrit_operation_rules(row, mscrit_req, ib_num, canal, is_skp, mes_code)
                if not op_errs:
                    perfect_match_found = True
                    break
                else:
                    formatted_op_errs = [f"META::{department}::{doctor}::{e}" if not e.startswith("META::") else e for e in op_errs]
                    candidate_errors.extend(formatted_op_errs)
                    
            if not perfect_match_found:
                unique_candidate_errors = list(dict.fromkeys(candidate_errors))
                errors.extend(unique_candidate_errors)
    else:
        if has_diag_error:
            error_msg = f"META::{department}::{doctor}::ИБ {ib_num}: Базовая проверка диагноза: {diag_error_msg}."
            if department in DIFFICULT_DEPARTMENTS:
                if patient_type == 'НИЛ':
                    hint_html = _get_hints_for_msmkbe(mes_code, ref_msmkbe)
                else:
                    hint_html = _get_hints_for_reeskp(mes_code, ref_reeskp) if is_skp else _get_hints_for_mscrit(mes_code, ref_mscrit)
                error_msg += f"<div class='hint-wrapper'>{hint_html}</div>"
            errors.append(error_msg)
        elif not is_skp and mscrit_match:
            errors.extend(_check_missing_operation_and_samotek(
                group, mscrit_match, ib_num, mes_code, mkb_code, canal, department, ref_mscrit, search_mkbs, doctor
            ))

    return errors

# --- ЛОГИКА ПАЦИЕНТОВ ---

def check_reanimation_logic(group, ib_num):
    errors = []
    try:
        group = _as_records(group)
        if not group:
            return errors
        col_in, col_out = _date_columns(group[0])

        if col_out not in group[0] or col_in not in group[0]:
            return [f"ИБ {ib_num}: [Реанимация] В таблицах не найдены колонки дат перевода для расчета дней."]
            
        unique_movs = _unique_rows(group, col_in, col_out, 'Отделение')
        last_mov = _sort_movements(unique_movs, col_in, col_out)[-1]
        rean_rows = [r for r in unique_movs if 'реанимац' in str(r['Отделение']).lower()]

        for row in rean_rows or unique_movs:
            mes_code = str(row.get('МЭС. Код', group[0]['МЭС. Код'])).split('.')[0].strip()
            row_dept = str(row.get('Отделение', 'Реанимации')).strip()
            row_doc = _get_doc(row)

            is_last_movement = row is last_mov
            
            if mes_code not in REANIMATION_CODES:
                if is_last_movement:
                    continue
                else:
                    errors.append(f"META::{row_dept}::{row_doc}::ИБ {ib_num}: [Реанимация] Ошибка МЭС: в '{row_dept}' указан непрофильный МЭС <b>{mes_code}</b>. Для нахождения в реанимации требуется специальный МЭС.")
                    continue 

            if pd.notna(row[col_in]) and pd.notna(row[col_out]):
                d_in = pd.to_datetime(row[col_in], dayfirst=True)
                d_out = pd.to_datetime(row[col_out], dayfirst=True)

                hours = (d_out - d_in).total_seconds() / 3600.0
                if hours <= 0: 
                    continue

                days = (d_out.date() - d_in.date()).days
                if days == 0: days = 1

                if hours < 12:
                    expected_codes = ['053029', '53029', '056029', '56029']
                    time_str = f"{round(hours, 1)} часов"
                elif days <= 2:
                    expected_codes = ['083010', '83010']
                    time_str = f"{days} дней"
                elif 3 <= days <= 4:
                    expected_codes = ['083020', '83020']
                    time_str = f"{days} дней"
                elif 5 <= days <= 6:
                    expected_codes = ['083030', '83030']
                    time_str = f"{days} дней"
                elif 7 <= days <= 8:
                    expected_codes = ['083040', '83040']
                    time_str = f"{days} дней"
                else:
                    expected_codes = ['083050', '83050']
                    time_str = f"{days} дней"
                    
                if mes_code not in expected_codes:
                    errors.append(f"META::{row_dept}::{row_doc}::ИБ {ib_num}: [Реанимация] В '{row_dept}' пациент находился <b>{time_str}</b>. По правилам ожидался один из МЭС: <b>{expected_codes}</b>, но у вас указан <b>'{mes_code}'</b>.")

    except Exception as e:
        errors.append(f"ИБ {ib_num}: [Реанимация] Программная ошибка при расчете времени ({e}).")

    return errors

def check_nil_patient(group, ref_msmkbe, ref_mscrit, ref_mkb10):
    return _check_patient(group, ref_msmkbe, ref_mscrit, None, ref_mkb10, 'НИЛ')


def check_standard_patient(group, ref_msmkbe, ref_mscrit, ref_reeskp, ref_mkb10, patient_type):
    return _check_patient(group, ref_msmkbe, ref_mscrit, ref_reeskp, ref_mkb10, patient_type)


def _check_patient(group, ref_msmkbe, ref_mscrit, ref_reeskp, ref_mkb10, patient_type):
    # При отдельном вызове функций можно по-прежнему передавать таблицы.
    # В main все индексы уже построены один раз для всего месяца.
    group = _as_records(group)
    if isinstance(ref_mscrit, pd.DataFrame):
        ref_mscrit = _MscritIndex(ref_mscrit)
    if isinstance(ref_msmkbe, pd.DataFrame):
        ref_msmkbe = _index_msmkbe(ref_msmkbe)
    if isinstance(ref_reeskp, pd.DataFrame):
        ref_reeskp = _index_reeskp(ref_reeskp)
    if isinstance(ref_mkb10, pd.DataFrame):
        ref_mkb10 = set(ref_mkb10['Шифр'])

    errors = []
    first = group[0]
    mes_code = str(first['МЭС. Код']).split('.')[0].strip()
    mkb_code = str(first['Диагноз. МКБ-10']).strip().upper()
    mkb_base = mkb_code.split('.')[0]
    ib_num = first['ИБ_clean']
    department = str(first['Отделение']).strip().lower()
    doctor = _get_doc(first)
    canal = first['Канал по ДЗМ-56']
    mes_name = str(first['МЭС. Название']).lower()
    is_skp = 'стационар кратковременного пребывания' in mes_name

    search_mkbs = [mkb_code, 'XXX.X', 'ХХХ.Х']
    is_invalid_extension = False
    
    if mkb_code in ref_mkb10:
        search_mkbs.append(mkb_base)
    elif '.' in mkb_code and mkb_base in ref_mkb10:
        is_invalid_extension = True
        
    diag_err_reason = f"расширение <b>{mkb_code}</b> не предусмотрено справочником МКБ-10 (используйте базовый <b>{mkb_base}</b>)" if is_invalid_extension else f"указанный МКБ <b>{mkb_code}</b> не подходит для МЭС <b>{mes_code}</b>"
    
    has_diag_error = False
    diag_error_msg = ""

    mscrit_match = ref_mscrit.match(mes_code, search_mkbs)
    if patient_type == 'НИЛ':
        if not ref_msmkbe.match(mes_code, search_mkbs):
            has_diag_error = True
            if mes_code not in ref_msmkbe.by_mes:
                diag_error_msg = f"МЭС <b>{mes_code}</b> не найден в справочнике msmkbe"
            else:
                diag_error_msg = diag_err_reason
    elif is_skp:
        reeskp_match = ref_reeskp.match(mes_code, search_mkbs)
        if not reeskp_match:
            has_diag_error = True
            mes_exists = mes_code in ref_reeskp.by_mes
            tag = "[СКП]" if patient_type in ['ИН', 'ИНОГОРОДНИЙ'] else "[СКП ЗЛ]"
            
            if not mes_exists:
                diag_error_msg = f"{tag} МЭС <b>{mes_code}</b> не найден в справочнике reeskp"
            else:
                diag_error_msg = f"{tag} {diag_err_reason}"
        else:
            if patient_type in ['ИН', 'ИНОГОРОДНИЙ']:
                priznak = ref_reeskp.frame['Признак оплаты иногородним'].iat[reeskp_match[0]]
                if priznak != 1:
                    errors.append(f"META::{department}::{doctor}::ИБ {ib_num}: [СКП] Ошибка признака оплаты: для иногородних он должен быть '<b>1</b>', а у вас стоит '<b>{priznak}</b>'.")
    elif not mscrit_match:
        has_diag_error = True
        if mes_code not in ref_mscrit.by_mes:
            diag_error_msg = f"МЭС <b>{mes_code}</b> не найден в справочнике mscrit"
        else:
            diag_error_msg = diag_err_reason

    op_errors = _validate_operations_and_diagnoses(
        group, ref_mscrit, ref_msmkbe, ref_reeskp, mes_code, mkb_code, search_mkbs, mscrit_match,
        ib_num, department, canal, is_skp, has_diag_error, diag_error_msg, patient_type, doctor
    )
    errors.extend(op_errors)
    
    return errors


def _confirmed_rows(df_checked, actual_cols):
    """Сохраняем старое условие КИС и отдельно учитываем явное подтверждение."""
    df_clean = df_checked[actual_cols].fillna('')
    if 'ИД ПУМП' not in df_clean.columns:
        return df_clean

    pump_ids = df_clean['ИД ПУМП'].astype(str).str.strip()
    valid = ~pump_ids.isin(['0', '0.0', 'nan', ''])
    marker = 'Подтверждено оператором'
    if marker in df_checked.columns:
        manual = df_checked[marker].fillna('').astype(str).str.strip().eq('Да')
        required = ['№ МК', 'Отделение', 'Дата окончания']
        if all(c in df_clean for c in required):
            for col in required:
                manual &= df_clean[col].astype(str).str.strip().ne('')
            valid |= manual
    return df_clean.loc[valid].copy()


def main():
    start_time = time.time()
    INPUT_DIR = 'input_data/'
    REF_DIR = 'references/'

    print("=== ЗАПУСК СКРИПТА Mscrit Checker ===")

    if not os.path.exists(INPUT_DIR) or not os.path.exists(REF_DIR):
        os.makedirs(INPUT_DIR, exist_ok=True)
        os.makedirs(REF_DIR, exist_ok=True)
        print("Созданы папки 'input_data' и 'references'.")
        print("Пожалуйста, положите рабочие таблицы и справочники в папки и запустите программу снова.")
        input("\nНажмите Enter для выхода...")
        return

    try:
        mov_files = glob.glob(os.path.join(INPUT_DIR, '*Движение*.xls*'))
        disch_files = glob.glob(os.path.join(INPUT_DIR, '*Выписанные*.xls*'))
        op_files = glob.glob(os.path.join(INPUT_DIR, '*Операции*.xls*'))

        if not mov_files: raise FileNotFoundError("Не найден файл со словом 'Движение' в папке input_data")
        if not disch_files: raise FileNotFoundError("Не найден файл со словом 'Выписанные' в папке input_data")
        if not op_files: raise FileNotFoundError("Не найден файл со словом 'Операции' в папке input_data")

        mov_file = mov_files[0]
        disch_file = disch_files[0]
        op_file = op_files[0]

        msmkbe_file = os.path.join(REF_DIR, 'msmkbe_.csv')
        mscrit_file = os.path.join(REF_DIR, 'mscrit_.csv')
        reeskp_file = os.path.join(REF_DIR, 'reeskp_.csv')
        mkb10_file = os.path.join(REF_DIR, 'mkb10__.csv')
        
        df_merged = load_and_merge_data(mov_file, disch_file, op_file)
        
        # В большом справочнике читаем только поля, участвующие в проверках.
        mscrit_columns = {
            'Код медицинской услуги', 'Код диагноза', 'Код хирургической операции',
            'Код типа анестезии', 'Обязательность отметки операции как основной',
            'Допустимость госпитализации "самотёк"',
        }
        ref_msmkbe = pd.read_csv(msmkbe_file, sep=';', encoding='windows-1251')
        ref_mscrit = pd.read_csv(
            mscrit_file, sep=';', encoding='windows-1251', usecols=lambda col: col in mscrit_columns
        )
        ref_reeskp = pd.read_csv(reeskp_file, sep=';', encoding='windows-1251')
        ref_mkb10 = pd.read_csv(mkb10_file, sep=';', encoding='windows-1251', usecols=['Шифр'])

        ref_msmkbe['Код медицинской услуги'] = ref_msmkbe['Код медицинской услуги'].astype(str).str.split('.').str[0].str.strip()
        ref_msmkbe['Код диагноза (шифр по МКБ-10)'] = ref_msmkbe['Код диагноза (шифр по МКБ-10)'].astype(str).str.strip().str.upper()
        
        ref_mscrit['Код медицинской услуги'] = ref_mscrit['Код медицинской услуги'].astype(str).str.split('.').str[0].str.strip()
        ref_mscrit['Код диагноза'] = ref_mscrit['Код диагноза'].astype(str).str.strip().str.upper()
        ref_mscrit['Код хирургической операции'] = ref_mscrit['Код хирургической операции'].astype(str).str.strip()
        
        ref_reeskp['Код услуги'] = ref_reeskp['Код услуги'].astype(str).str.split('.').str[0].str.strip()
        ref_reeskp['код диагноза'] = ref_reeskp['код диагноза'].astype(str).str.strip().str.upper()

        ref_mkb10 = set(ref_mkb10['Шифр'].astype(str).str.strip().str.upper())
        ref_msmkbe = _index_msmkbe(ref_msmkbe)
        ref_reeskp = _index_reeskp(ref_reeskp)
        ref_mscrit = _MscritIndex(ref_mscrit)
        
        # --- ЗАГРУЗКА КЛИНИЧЕСКИХ РЕКОМЕНДАЦИЙ ---
        recs_file = os.path.join(REF_DIR, 'recommendations.xlsx')
        recs_dict = {}
        if os.path.exists(recs_file):
            all_sheets = pd.read_excel(recs_file, sheet_name=None)
            ref_recs = pd.concat(all_sheets.values(), ignore_index=True)
            ref_recs.columns = ref_recs.columns.str.strip()
            
            if 'Код услуги' in ref_recs.columns:
                ref_recs['Код услуги'] = ref_recs['Код услуги'].ffill()
                ref_recs['Код услуги'] = ref_recs['Код услуги'].astype(str).str.split('.').str[0].str.strip()
                ref_recs = ref_recs.fillna('')
                
                for code, group_df in ref_recs.groupby('Код услуги'):
                    records = group_df[['Обязательность', 'Критерии экспертизы', 'Документ', 'Поле документа']].to_dict('records')
                    recs_dict[code] = records
        else:
            print("⚠️ Файл recommendations.xlsx не найден в папке references. Подсказки по клиническим критериям будут отключены.")
        
        # --- ЗАГРУЗКА РЕКОМЕНДАЦИЙ ДЛЯ ЭКСТРЕННОЙ ГОСПИТАЛИЗАЦИИ ---
        emerg_file = os.path.join(REF_DIR, 'emergency_recs.xlsx')
        emerg_dict = {}
        if os.path.exists(emerg_file):
            emerg_df = pd.read_excel(emerg_file)
            emerg_df.columns = emerg_df.columns.astype(str).str.replace('\n', '').str.replace('\r', '').str.strip()
            
            if 'Код услуги' in emerg_df.columns and 'Код по МКБ-10' in emerg_df.columns:
                emerg_df['Код услуги'] = emerg_df['Код услуги'].astype(str).str.split('.').str[0].str.strip().str.lstrip('0')
                emerg_df['Код по МКБ-10'] = emerg_df['Код по МКБ-10'].astype(str).str.strip().str.upper()
                emerg_df = emerg_df.fillna('')
                
                for r in emerg_df.to_dict('records'):
                    m = r['Код услуги']
                    d = r['Код по МКБ-10']
                    key = f"{m}_{d}"
                    if key not in emerg_dict:
                        emerg_dict[key] = []

                    emerg_dict[key].append({
                        '№ п/п': r.get('№ п/п', ''),
                        'Код услуги': m,
                        'Наименование услуги': r.get('Наименование услуги', ''),
                        'Код по МКБ-10': d,
                        'Критерии': r.get('Критерии экстренной госпитализации', ''),
                        'Профиль': r.get('Профиль', '')
                    })
        else:
            print("⚠️ Файл emergency_recs.xlsx не найден в папке references. Подсказки по экстренной госпитализации будут отключены.")

        all_errors = []
        
        if 'Тип оплаты' in df_merged.columns:
            excluded_types = [
                'ПМУ', 
                'ПМУ (С ФИЗ.ЛИЦОМ)', 
                'ПМУ (С ЮР.ЛИЦОМ)', 
                'ДМС', 
                'БЮДЖЕТ', 
                'ГОС. ЗАДАНИЕ'
            ]
            
            df_merged = df_merged[~df_merged['Тип оплаты'].astype(str).str.upper().str.strip().isin(excluded_types)]

        EXCLUDE_FILE = 'exclude_ibs.txt'
        ignored_ibs = set()
        
        if os.path.exists(EXCLUDE_FILE):
            with open(EXCLUDE_FILE, 'r', encoding='utf-8') as f:
                ignored_ibs = {line.strip() for line in f if line.strip() and not line.strip().startswith('#')}
            print(f"ℹ️ Загружен список исключений: {len(ignored_ibs)} ИБ будут автоматически пропущены.")
        else:
            with open(EXCLUDE_FILE, 'w', encoding='utf-8') as f:
                f.write("# Вписывайте сюда номера ИБ (каждый номер строго с новой строки),\n")
                f.write("# которые невозможно исправить, чтобы скрипт их не проверял.\n")
            print(f"ℹ️ Создан пустой файл исключений '{EXCLUDE_FILE}'.")
        cleaned_ignored = {re.sub(r'-\d{4}', '', x).strip() for x in ignored_ibs}
        # Порядок ИБ и строк внутри ИБ тот же, что у groupby('ИБ_clean').
        grouped = defaultdict(list)
        for row in df_merged.to_dict('records'):
            if pd.notna(row['ИБ_clean']):
                grouped[row['ИБ_clean']].append(row)
        del df_merged
        print(f"Обнаружено пациентов (ИБ): {len(grouped)}. Начинаю проверку...")
        dead_patients_dict = {}

        for ib in sorted(grouped):
            group = grouped[ib]
            ib_str = re.sub(r'-\d{4}', '', str(ib)).strip()
            if ib_str in cleaned_ignored:
                print(f"ℹ️ История болезни {ib} автоматически пропущена (в списке исключений)")
                continue
                
            debug_print(f"--- Обработка ИБ: {ib} ---")

            unique_movements = _unique_rows(group, 'МЭС. Код', 'Отделение')
            dept_errors = _check_department_rules(unique_movements, ib)
            if dept_errors:
                for err in dept_errors:
                    if err.startswith("META::"):
                        _, spec_dept, spec_doc, msg = err.split("::", 3)
                        all_errors.append({'department': spec_dept, 'doctor': spec_doc, 'message': msg})
                    else:
                        department_fallback = str(group[0]['Отделение']).strip()
                        doc_fallback = _get_doc(group[0])
                        all_errors.append({'department': department_fallback, 'doctor': doc_fallback, 'message': err})
                continue 
                
            temp_errors = []

            is_dead = str(group[0].get('Умер', '')).strip().lower() == 'да'
            if is_dead:
                date_col = 'Дата выбытия'
                if 'Дата выбытия_mov' in group[0]:
                    date_col = 'Дата выбытия_mov'
                elif 'Дата выбытия_disch' in group[0]:
                    date_col = 'Дата выбытия_disch'

                last_mov = group[-1]
                if len(group) > 1 and date_col in group[0]:
                    dates = pd.Series([r[date_col] for r in group])
                    order = pd.to_datetime(dates, dayfirst=True, errors='coerce').sort_values().index
                    last_mov = group[order[-1]]

                prer_code = str(last_mov.get('Код прерывания госпитализации', '')).split('.')[0].strip()
                
                if prer_code != '5':
                    last_dept = str(last_mov.get('Отделение', 'Неизвестно')).strip()
                    doc = _get_doc(last_mov)
                    temp_errors.append(f"META::{last_dept}::{doc}::ИБ {ib}: Ошибка прерывания: Пациент числится как умерший, но в последнем движении код прерывания указан '<b>{prer_code}</b>' вместо '<b>5</b>'.")

                date_val = last_mov.get(date_col, '')
                date_str = str(date_val).strip()
                
                try:
                    clean_date_str = date_str.split(' ')[0]
                    if '.' in clean_date_str:
                        discharge_date = datetime.strptime(clean_date_str, '%d.%m.%Y').date()
                    elif '-' in clean_date_str:
                        discharge_date = datetime.strptime(clean_date_str, '%Y-%m-%d').date()
                    else:
                        discharge_date = None
                        
                    if discharge_date:
                        dead_patients_dict[ib_str] = discharge_date
                        print(f"💀 ИБ {ib_str}: пациент умер, дата выбытия зафиксирована как {discharge_date}")
                except Exception as e:
                    print(f"⚠️ Ошибка парсинга даты для умершего {ib_str}: {e}")
            
            if any(
                'реанимац' in str(row['Отделение']).lower()
                or 'реанимация' in str(row['МЭС. Название']).lower()
                or str(row['МЭС. Код']).strip() in REANIMATION_CODES
                for row in group
            ):
                temp_errors.extend(check_reanimation_logic(group, ib))
                
            temp_errors.extend(_check_interruption_code(group, ib))
            temp_errors.extend(check_consistent_mes_per_dept(group, ib))

            # Как и раньше, операции берём по МЭС во всех отделениях этой ИБ.
            by_mes = defaultdict(list)
            for row in group:
                by_mes[row['МЭС. Код']].append(row)

            for mov_row in unique_movements:
                mes_code = str(mov_row['МЭС. Код']).strip()
                target_mes = mes_code.lstrip('0')
                is_pure_rean_mes = mes_code in REANIMATION_CODES or target_mes in REANIMATION_CODES
                
                department = str(mov_row['Отделение']).strip()
                doctor = _get_doc(mov_row)

                if mes_code in recs_dict or target_mes in recs_dict:
                    found_mes = mes_code if mes_code in recs_dict else target_mes
                    temp_errors.append(f"META::{department}::{doctor}::ИБ {ib}: 💡 <b>Клинические рекомендации:</b> для МЭС <span class='clickable-mes' onclick='openModal(\"{found_mes}\")'>{mes_code}</span> имеются обязательные критерии. Кликните на номер МЭС для просмотра.")

                sub_group = by_mes[mov_row['МЭС. Код']]
                canal = str(sub_group[0].get('Канал по ДЗМ-56', '')).strip().lower()

                if canal in ['самотек', 'самотёк', '103 поликлиника']:
                    mkb_code_full = str(sub_group[0].get('Диагноз. МКБ-10', '')).strip().upper()
                    mkb_base = mkb_code_full.split('.')[0]
                    
                    key_full = f"{target_mes}_{mkb_code_full}"
                    key_base = f"{target_mes}_{mkb_base}"
                    
                    found_emerg_key = None
                    if key_full in emerg_dict: found_emerg_key = key_full
                    elif key_base in emerg_dict: found_emerg_key = key_base
                    elif f"{mes_code}_{mkb_code_full}" in emerg_dict: found_emerg_key = f"{mes_code}_{mkb_code_full}"
                    elif f"{mes_code}_{mkb_base}" in emerg_dict: found_emerg_key = f"{mes_code}_{mkb_base}"
                    
                    if found_emerg_key:
                        temp_errors.append(f"META::{department}::{doctor}::ИБ {ib}: 💡 <b>Экстренная госпитализация:</b> Этот пациент поступил по каналу 'самотёк'. Для МЭС <span class='clickable-mes' style='background:#e67e22;' onclick='openEmergModal(\"{found_emerg_key}\")'>{mes_code}</span> и диагноза <b>{mkb_code_full}</b> есть критерии экстренности. Кликните на МЭС для просмотра.")

                if not is_pure_rean_mes:
                    patient_type = str(sub_group[0].get('ПУМП. Тип пациента', 'UNKNOWN')).strip().upper()
                    
                    if patient_type == 'НР':
                        mother_ib = str(ib).split('/')[0].strip()
                        if mother_ib in grouped:
                            patient_type = str(grouped[mother_ib][0]['ПУМП. Тип пациента']).strip().upper()
                            
                    if patient_type == 'NAN' or patient_type == '':
                        continue
                        
                    if patient_type == 'НИЛ':
                        debug_print(f"ИБ {ib}: Проверка НИЛ (МЭС {mes_code})")
                        temp_errors.extend(check_nil_patient(sub_group, ref_msmkbe, ref_mscrit, ref_mkb10))
                    elif patient_type in ['ИН', 'ИНОГОРОДНИЙ', 'ЗЛ', 'НР']: 
                        debug_print(f"ИБ {ib}: Проверка Стандарт (МЭС {mes_code})")
                        temp_errors.extend(check_standard_patient(sub_group, ref_msmkbe, ref_mscrit, ref_reeskp, ref_mkb10, patient_type))
                    else:
                        temp_errors.append(f"META::{department}::{doctor}::ИБ {ib}: Невозможно классифицировать пациента (тип: <b>'{patient_type}'</b>).")
            
            # 3. СБОР И ОЧИСТКА ОШИБОК
            unique_temp_errors = list(dict.fromkeys(temp_errors))
            
            for err in unique_temp_errors:
                if err.startswith("META::"):
                    parts = err.split("::", 3)
                    if len(parts) == 4:
                        _, spec_dept, spec_doc, msg = parts
                        all_errors.append({'department': spec_dept, 'doctor': spec_doc, 'message': msg})
                    else:
                        all_errors.append({'department': 'Неизвестно', 'doctor': 'Не указан', 'message': err})
                else:
                    department_fallback = str(group[-1]['Отделение']).strip()
                    doctor_fallback = _get_doc(group[-1])
                    all_errors.append({'department': department_fallback, 'doctor': doctor_fallback, 'message': err})
                
        # Освобождаем индексы и движения до загрузки проверенных карт и сборки HTML.
        del grouped, ref_mscrit, ref_msmkbe, ref_reeskp, ref_mkb10

        print("\n" + "="*50)
        print(f"ПРОВЕРКА ЗАВЕРШЕНА. НАЙДЕНО ОШИБОК И ПОДСКАЗОК: {len(all_errors)}")
        print("="*50)

        for err_dict in all_errors:
            clean_msg = re.sub(r'<[^>]+>', '', err_dict['message'])
            print(f"[{err_dict['department']} | {err_dict['doctor']}] {clean_msg}")

        checked_data = []
        try:
            preferred = os.path.join(INPUT_DIR, 'Проверенные.xlsx')
            checked_files = [preferred] if os.path.isfile(preferred) else [
                f for f in glob.glob(os.path.join(INPUT_DIR, '*Проверенные*.xls*'))
                if not os.path.basename(f).startswith('~$')
            ]
            if checked_files:
                checked_file_path = checked_files[0]
                df_checked = pd.read_excel(checked_file_path, dtype={'№ МК': object})

                df_checked.columns = df_checked.columns.str.strip()

                target_cols = ['№ МК', 'Отделение', 'Сотрудник', 'Тип пациента', 'Дата окончания', 'ИД ПУМП']

                actual_cols = [col for col in target_cols if col in df_checked.columns]
                
                if len(actual_cols) >= 4:
                    df_clean = _confirmed_rows(df_checked, actual_cols)

                    if 'Дата окончания' in df_clean.columns:
                        def format_ru_date(val):
                            val = str(val).strip()
                            if not val or val.lower() == 'nan': return 'Нет даты'
                            date_part = val.split(' ')[0]
                            if '-' in date_part and len(date_part) == 10:
                                parts = date_part.split('-')
                                if len(parts[0]) == 4:
                                    return f"{parts[2]}.{parts[1]}.{parts[0]}"
                            return date_part.replace('-', '.')
                        
                        df_clean['Дата выбытия'] = df_clean['Дата окончания'].apply(format_ru_date)
                    else:
                        df_clean['Дата выбытия'] = 'Нет даты'

                    final_html_cols = ['№ МК', 'Отделение', 'Сотрудник', 'Тип пациента', 'Дата выбытия']
                    html_cols_to_keep = [c for c in final_html_cols if c in df_clean.columns]

                    # --- ФИЛЬТРАЦИЯ УМЕРШИХ ДЛЯ ПРОВЕРЕННЫХ ---
                    today_date = datetime.now().date()
                    valid_checked_records = []
                    
                    for record in df_clean[html_cols_to_keep].to_dict('records'):
                        rec_ib = str(record.get('№ МК', '')).replace('.0', '').strip()
                        rec_ib_clean = rec_ib.split('-')[0].strip()
                        if rec_ib_clean in dead_patients_dict:
                            discharge_date = dead_patients_dict[rec_ib_clean]
                            if today_date < discharge_date + timedelta(days=3):
                                print(f"ℹ️ Проверенная ИБ {rec_ib} (Умер) скрыта из отчета. Появится на 4-й день.")
                                continue
                                
                        valid_checked_records.append(record)

                    checked_data = valid_checked_records

                    source = 'КИС или оператор' if 'Подтверждено оператором' in df_checked else 'ИД ПУМП > 0'
                    print(f"✅ Успешно загружено проверенных карт ({source}): {len(checked_data)}")
                else:
                    print(f"⚠️ В файле {checked_file_path} не найдены нужные колонки.")
            else:
                print("⚠️ Файл с проверенными картами (*Проверенные*.xls*) не найден в input_data.")
        except Exception as e:
            print(f"⚠️ Ошибка при обработке файла проверенных карт: {e}")

        if all_errors or checked_data:
            current_time = datetime.now().strftime("%d.%m.%Y_%H-%M")
            report_name = f"🔥_ОШИБКИ_И_КАРТЫ_{current_time}🔥.html"
            generate_html_report(all_errors, recs_dict, checked_data, emerg_dict, output_path=os.path.join(INPUT_DIR, report_name))

        end_time = time.time()
        execution_time = end_time - start_time
        print(f"\n⏱️ Общее время выполнения скрипта: {execution_time:.2f} секунд ({execution_time/60:.2f} минут)")

    except Exception as e:
        print("\n" + "!"*50)
        print(f"ПРОИЗОШЛА КРИТИЧЕСКАЯ ОШИБКА:")
        print(e)
        traceback.print_exc()
        print("!"*50)
        
    input("\nНажмите Enter, чтобы закрыть программу...")

if __name__ == "__main__":
    main()
