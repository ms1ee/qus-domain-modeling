"""Export helpers: Excel/CSV output, split-by-field export and format rule application."""

import codecs
import os
import re

import pandas as pd

from data_formatter import apply_rules

MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')
RESERVED_SHEET_NAMES = {"history"}


def sanitize_file_name(name):
    cleaned = _INVALID_FILE_CHARS.sub("_", str(name)).strip(" .")
    return cleaned[:100] or "unnamed"


def sanitize_sheet_name(name, used_names):
    """Make a legal Excel worksheet name that is unique (case-insensitive) within used_names."""
    cleaned = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not cleaned:
        cleaned = "Sheet"
    cleaned = cleaned[:MAX_SHEET_NAME_LENGTH]
    taken = {n.lower() for n in used_names} | RESERVED_SHEET_NAMES
    candidate = cleaned
    counter = 1
    while candidate.lower() in taken:
        suffix = f"_{counter}"
        candidate = cleaned[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        counter += 1
    used_names.add(candidate)
    return candidate


def _is_missing(value):
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def split_by_column(df, column):
    """Split df by the distinct values of column. Returns dict: label -> DataFrame."""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    groups = {}
    for value, sub in df.groupby(column, sort=False, dropna=False):
        label = "空值" if _is_missing(value) else str(value)
        base = label
        counter = 1
        while label in groups:
            label = f"{base}_{counter}"
            counter += 1
        groups[label] = sub.reset_index(drop=True)
    return groups


def _apply(df, format_rules):
    if not format_rules:
        return df
    out, warnings_list = apply_rules(df, format_rules)
    for message in warnings_list:
        print(f"警告：{message}")
    return out


def _with_extension(path, extension):
    if not path.lower().endswith(extension):
        path += extension
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    return path


def export_excel(df, path, format_rules=None):
    path = _with_extension(path, ".xlsx")
    out = _apply(df, format_rules)
    out.to_excel(path, index=False, engine="openpyxl")
    return path


def export_split_excel(df, column, path, format_rules=None):
    """One workbook; each distinct value becomes a legal worksheet name. Returns sheet count."""
    path = _with_extension(path, ".xlsx")
    out = _apply(df, format_rules)
    groups = split_by_column(out, column)
    used = set()
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for label, sub in groups.items():
            sheet_name = sanitize_sheet_name(label, used)
            sub.to_excel(writer, sheet_name=sheet_name, index=False)
    return len(groups)


def export_split_excel_files(df, column, directory, format_rules=None, base_name=""):
    """One independent Excel file per distinct value. Returns list of file paths."""
    os.makedirs(directory, exist_ok=True)
    out = _apply(df, format_rules)
    groups = split_by_column(out, column)
    paths = []
    used_names = set()
    for label, sub in groups.items():
        raw_name = f"{base_name}_{label}" if base_name else label
        file_name = sanitize_file_name(raw_name)
        candidate = file_name
        counter = 1
        while candidate.lower() in used_names:
            candidate = f"{file_name}_{counter}"
            counter += 1
        used_names.add(candidate.lower())
        path = os.path.join(directory, candidate + ".xlsx")
        sub.to_excel(path, index=False, engine="openpyxl")
        paths.append(path)
    return paths


def _check_encoding(encoding):
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc


def export_csv(df, path, delimiter=",", encoding="utf-8-sig", format_rules=None):
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    _check_encoding(encoding)
    path = _with_extension(path, ".csv")
    out = _apply(df, format_rules)
    out.to_csv(path, index=False, sep=delimiter, encoding=encoding)
    return path


def export_split_csv(df, column, directory, delimiter=",", encoding="utf-8-sig",
                     format_rules=None, base_name=""):
    """One CSV file per distinct value of column. Returns list of file paths."""
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    _check_encoding(encoding)
    os.makedirs(directory, exist_ok=True)
    out = _apply(df, format_rules)
    groups = split_by_column(out, column)
    paths = []
    used_names = set()
    for label, sub in groups.items():
        raw_name = f"{base_name}_{label}" if base_name else label
        file_name = sanitize_file_name(raw_name)
        candidate = file_name
        counter = 1
        while candidate.lower() in used_names:
            candidate = f"{file_name}_{counter}"
            counter += 1
        used_names.add(candidate.lower())
        path = os.path.join(directory, candidate + ".csv")
        sub.to_csv(path, index=False, sep=delimiter, encoding=encoding)
        paths.append(path)
    return paths
