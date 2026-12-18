"""数据拆分与导出模块：按字段拆分、Excel/CSV 导出。"""

import codecs
import os
import re

import pandas as pd

from .data_formatter import apply_format_rules, key_text

_ILLEGAL_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_ILLEGAL_FILE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
MAX_SHEET_NAME_LENGTH = 31


def validate_encoding(encoding):
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    return encoding


def _unique_name(name, used, max_length):
    used_lower = {u.lower() for u in used}
    candidate = name[:max_length]
    index = 1
    while candidate.lower() in used_lower:
        suffix = f"_{index}"
        candidate = name[:max_length - len(suffix)] + suffix
        index += 1
    return candidate


def sanitize_sheet_name(value, used=()):
    """将字段值转换为合法的 Excel 工作表名（<=31 字符，不含 []:*?/\\，不重复）。"""
    name = _ILLEGAL_SHEET_CHARS.sub("_", key_text(value)).strip().strip("'").strip()
    if not name:
        name = "Sheet"
    return _unique_name(name, used, MAX_SHEET_NAME_LENGTH)


def sanitize_file_name(value, used=()):
    """将字段值转换为合法的文件名主干（不含扩展名）。"""
    name = _ILLEGAL_FILE_CHARS.sub("_", key_text(value)).strip().rstrip(".")
    if not name:
        name = "unnamed"
    return _unique_name(name, used, 100)


def split_groups(df, split_column):
    """按拆分字段的取值分组，返回 [(取值文本, 子 DataFrame), ...]。"""
    if split_column not in df.columns:
        raise KeyError(f"字段不存在：{split_column}")
    groups = []
    for key, subset in df.groupby(split_column, sort=False, dropna=True):
        groups.append((key_text(key), subset.copy()))
    if not groups:
        raise ValueError("拆分字段没有有效取值")
    return groups


def _prepare(subset, apply_format, format_rules):
    if apply_format and format_rules:
        return apply_format_rules(subset, format_rules)
    return subset


def export_split_excel(df, split_column, output_dir, apply_format=False, format_rules=None):
    """按字段取值拆分，每个取值输出一个独立的 Excel 文件（工作表名即合法取值）。"""
    groups = split_groups(df, split_column)
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    used_stems = []
    for value, subset in groups:
        stem = sanitize_file_name(value, used_stems)
        used_stems.append(stem)
        path = os.path.join(output_dir, f"{stem}.xlsx")
        sheet = sanitize_sheet_name(value)
        data = _prepare(subset, apply_format, format_rules)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_split_workbook(df, split_column, file_path, apply_format=False, format_rules=None):
    """按字段取值拆分，输出到同一个 Excel 工作簿的多个工作表中。"""
    groups = split_groups(df, split_column)
    parent = os.path.dirname(os.path.abspath(file_path))
    os.makedirs(parent, exist_ok=True)
    used_sheets = []
    with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
        for value, subset in groups:
            sheet = sanitize_sheet_name(value, used_sheets)
            used_sheets.append(sheet)
            data = _prepare(subset, apply_format, format_rules)
            data.to_excel(writer, sheet_name=sheet, index=False)
    return file_path


def export_split_csv(df, split_column, output_dir, delimiter=",", encoding="utf-8-sig",
                     apply_format=False, format_rules=None):
    """按字段取值拆分，批量导出 CSV 文件。"""
    if not delimiter:
        raise ValueError("分隔符不能为空")
    validate_encoding(encoding)
    groups = split_groups(df, split_column)
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    used_stems = []
    for value, subset in groups:
        stem = sanitize_file_name(value, used_stems)
        used_stems.append(stem)
        path = os.path.join(output_dir, f"{stem}.csv")
        data = _prepare(subset, apply_format, format_rules)
        data.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        paths.append(path)
    return paths


def export_excel(df, file_path):
    """将 DataFrame 导出为单个 Excel 文件。"""
    parent = os.path.dirname(os.path.abspath(file_path))
    os.makedirs(parent, exist_ok=True)
    df.to_excel(file_path, index=False, engine="openpyxl")
    return file_path
