"""Data splitting and export to Excel and CSV."""

import codecs
import os
import re

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]')


def _unique_name(name, used):
    candidate = name
    counter = 1
    used_lower = {u.lower() for u in used}
    while candidate.lower() in used_lower:
        suffix = f"_{counter}"
        candidate = name[: MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        counter += 1
    used.append(candidate)
    return candidate


def legal_sheet_name(value, used=None):
    """Convert a value into a legal Excel worksheet name (<=31 chars, no []:*?/\\)."""
    name = _INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    name = name[:MAX_SHEET_NAME_LENGTH] or "Sheet"
    if used is None:
        return name
    return _unique_name(name, used)


def legal_file_name(value):
    """Convert a value into a legal file name (without extension)."""
    name = _INVALID_FILE_CHARS.sub("_", str(value)).strip().strip(".")
    return name[:100] or "unnamed"


def split_by_field(df, column):
    """Split df by the distinct non-missing values of column. Returns {name: DataFrame}."""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    groups = {}
    for key, sub in df.groupby(column, sort=False, dropna=True):
        name = str(key)
        base = name
        counter = 1
        while name in groups:
            name = f"{base}_{counter}"
            counter += 1
        groups[name] = sub.reset_index(drop=True)
    if not groups:
        raise ValueError("拆分字段没有有效取值。")
    return groups


def _check_encoding(encoding):
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc


def export_split_excel(groups, output_dir):
    """Export each group as an independent Excel file; sheet name is the legal field value."""
    if not groups:
        raise ValueError("没有可导出的数据。")
    os.makedirs(output_dir, exist_ok=True)
    used_files = []
    paths = []
    for key, sub in groups.items():
        file_base = _unique_name(legal_file_name(key), used_files)
        path = os.path.join(output_dir, file_base + ".xlsx")
        sheet = legal_sheet_name(key)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            sub.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_split_workbook(groups, path):
    """Export all groups into one workbook, one worksheet per group."""
    if not groups:
        raise ValueError("没有可导出的数据。")
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    used = []
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for key, sub in groups.items():
            sheet = legal_sheet_name(key, used)
            sub.to_excel(writer, sheet_name=sheet, index=False)
    return path


def export_excel(df, path, sheet_name="Sheet1"):
    """Export a single DataFrame to an Excel file."""
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=legal_sheet_name(sheet_name), index=False)
    return path


def export_split_csv(groups, output_dir, delimiter=",", encoding="utf-8-sig"):
    """Batch export groups to CSV files with the given delimiter and encoding."""
    if not groups:
        raise ValueError("没有可导出的数据。")
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    _check_encoding(encoding)
    os.makedirs(output_dir, exist_ok=True)
    used_files = []
    paths = []
    for key, sub in groups.items():
        file_base = _unique_name(legal_file_name(key), used_files)
        path = os.path.join(output_dir, file_base + ".csv")
        sub.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        paths.append(path)
    return paths
