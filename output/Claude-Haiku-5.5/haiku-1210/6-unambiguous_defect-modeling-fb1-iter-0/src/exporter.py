"""数据拆分与导出模块。"""
import os
import re

import pandas as pd

import data_processor

MAX_SHEET_NAME_LENGTH = 31
INVALID_SHEET_PATTERN = re.compile(r"[\[\]:*?/\\]")
INVALID_FILE_PATTERN = re.compile(r'[\\/:*?"<>|\r\n\t]')
RESERVED_SHEET_NAMES = {"history"}


def is_legal_sheet_name(name):
    """检查字符串是否可作为合法的 Excel 工作表名称。"""
    text = str(name)
    if not text or len(text) > MAX_SHEET_NAME_LENGTH:
        return False
    if INVALID_SHEET_PATTERN.search(text):
        return False
    if text.startswith("'") or text.endswith("'"):
        return False
    if text.lower() in RESERVED_SHEET_NAMES:
        return False
    return True


def _value_text(value):
    return "空值" if pd.isna(value) else str(value)


def make_sheet_name(value, used=()):
    """将字段值转换为合法且不重复的工作表名称。"""
    text = INVALID_SHEET_PATTERN.sub("_", _value_text(value)).strip("'")
    if text.lower() in RESERVED_SHEET_NAMES:
        text = text + "_"
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    existing = {u.lower() for u in used}
    candidate = text
    i = 1
    while candidate.lower() in existing:
        suffix = f"_{i}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        i += 1
    return candidate


def make_file_name(value):
    """将字段值转换为合法的文件名（不含扩展名）。"""
    text = INVALID_FILE_PATTERN.sub("_", _value_text(value)).strip().strip(".")
    return text or "未命名"


def _unique_name(base, used):
    name = base
    i = 1
    while name.lower() in used:
        name = f"{base}_{i}"
        i += 1
    used.add(name.lower())
    return name


def split_by_field(df, field):
    """按字段取值拆分数据，返回 {字段值: DataFrame}。"""
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    groups = {}
    for value, group in df.groupby(field, dropna=False, sort=False):
        groups[value] = group.reset_index(drop=True)
    return groups


def export_split_excel(df, field, output_dir, rules=None):
    """
    按字段值拆分，每个取值输出一个独立 Excel 文件，
    工作表名称使用经过合法性检查的字段值。
    rules 为可选的格式规则列表，导出前应用。
    返回 [{"file", "sheet", "rows", "adjusted"}, ...]。
    """
    os.makedirs(output_dir, exist_ok=True)
    data = data_processor.apply_formatting_rules(df, rules) if rules else df
    groups = split_by_field(data, field)
    outputs = []
    used_files = set()
    used_sheets = []
    for value, group in groups.items():
        sheet = make_sheet_name(value, used_sheets)
        used_sheets.append(sheet)
        file_name = _unique_name(make_file_name(value), used_files)
        path = os.path.abspath(os.path.join(output_dir, file_name + ".xlsx"))
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            group.to_excel(writer, sheet_name=sheet, index=False)
        outputs.append({
            "file": path,
            "sheet": sheet,
            "rows": len(group),
            "adjusted": sheet != _value_text(value),
        })
    return outputs


def export_csv_batch(df, output_dir, field=None, encoding="utf-8-sig", separator=",", rules=None):
    """
    批量导出 CSV。field 为空时导出为单个文件，否则按字段值拆分为多个文件。
    返回导出的文件路径列表。
    """
    os.makedirs(output_dir, exist_ok=True)
    data = data_processor.apply_formatting_rules(df, rules) if rules else df
    paths = []
    if not field:
        path = os.path.abspath(os.path.join(output_dir, "export.csv"))
        data.to_csv(path, index=False, encoding=encoding, sep=separator)
        return [path]
    used_files = set()
    for value, group in split_by_field(data, field).items():
        file_name = _unique_name(make_file_name(value), used_files)
        path = os.path.abspath(os.path.join(output_dir, file_name + ".csv"))
        group.to_csv(path, index=False, encoding=encoding, sep=separator)
        paths.append(path)
    return paths
