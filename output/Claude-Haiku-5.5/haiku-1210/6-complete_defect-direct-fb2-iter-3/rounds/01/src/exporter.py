"""Data splitting and Excel export."""

import os
import re

import pandas as pd

from .data_processor import apply_format_rules

MAX_SHEET_LEN = 31
_ILLEGAL_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_ILLEGAL_FILE_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def sanitize_sheet_name(value, used=None):
    """Turn an arbitrary value into a legal, unique Excel worksheet name."""
    text = _ILLEGAL_SHEET_CHARS.sub("_", str(value)).strip().strip("'").strip()
    if not text:
        text = "Sheet"
    used_lower = {u.lower() for u in (used or ())}
    candidate = text[:MAX_SHEET_LEN]
    counter = 1
    while candidate.lower() in used_lower:
        suffix = f"_{counter}"
        candidate = text[:MAX_SHEET_LEN - len(suffix)] + suffix
        counter += 1
    return candidate


def _safe_filename(text):
    cleaned = _ILLEGAL_FILE_CHARS.sub("_", str(text)).strip()
    return cleaned[:100] or "file"


def write_workbook(sheets, path):
    """Write a dict {sheet_name: DataFrame} to an .xlsx file."""
    if not sheets:
        raise ValueError("没有可写入的数据。")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    used = set()
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            sheet = sanitize_sheet_name(name, used)
            used.add(sheet)
            frame.to_excel(writer, sheet_name=sheet, index=False)
    return path


def split_by_column(df, column):
    """Split df by the values of column.

    Returns dict {legal_sheet_name: DataFrame}; sheet names come from the field values.
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    clean = df.dropna(subset=[column])
    groups = [(value, sub) for value, sub in
              clean.groupby(column, sort=False, observed=True)]
    groups.sort(key=lambda item: str(item[0]))

    result = {}
    used = set()
    for value, sub in groups:
        name = sanitize_sheet_name(value, used)
        used.add(name)
        result[name] = sub.reset_index(drop=True)
    return result


def export_split(df, column, out_dir, base_name, rules=None):
    """Split df by column and write one independent Excel file per group.

    Each file contains one worksheet named after the field value.
    If rules is given, formatting rules are applied before splitting.
    Returns the list of written file paths.
    """
    if rules:
        df = apply_format_rules(df, rules)
    groups = split_by_column(df, column)
    if not groups:
        raise ValueError("拆分字段没有有效取值，无法导出。")

    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for sheet, sub in groups.items():
        filename = f"{_safe_filename(base_name)}_{_safe_filename(sheet)}.xlsx"
        path = os.path.join(out_dir, filename)
        write_workbook({sheet: sub}, path)
        paths.append(path)
    return paths
</antml>
