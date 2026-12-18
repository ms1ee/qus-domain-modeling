"""Data splitting by field values and export to independent Excel files or CSV files,
with optional formatting rules applied during export."""
import csv
import os
import re

import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

import data_processor as dp
from analysis import check_column
from io_utils import infer_kind

_INVALID_CHARS = re.compile(r'[\\/:*?"<>|\[\]\x00-\x1f]')


def split_by_column(df, column):
    """Split the DataFrame by the distinct values of `column`. Returns dict value -> DataFrame."""
    check_column(df, column)
    keys = df[column].where(df[column].notna(), "缺失值").astype(str)
    groups = {}
    for key in sorted(keys.unique()):
        groups[key] = df[keys == key].reset_index(drop=True)
    return groups


def _sanitize(text, max_len):
    cleaned = _INVALID_CHARS.sub("_", str(text)).strip().strip("'").strip()
    if not cleaned:
        cleaned = "未命名"
    if cleaned.lower() == "history":
        cleaned = "History_1"
    return cleaned[:max_len]


def _unique(base, used):
    candidate = base
    i = 2
    while candidate.lower() in used:
        candidate = f"{base}_{i}"
        i += 1
    used.add(candidate.lower())
    return candidate


def apply_export_rules(df, rules):
    """Apply export formatting rules: decimals for numeric fields, date format for date fields."""
    rules = rules or {}
    decimals = rules.get("decimals")
    date_format = rules.get("date_format")
    result = df.copy()
    for col in list(result.columns):
        series = result[col]
        if decimals is not None and is_numeric_dtype(series) and not is_bool_dtype(series):
            result[col] = series.round(decimals)
        if date_format and infer_kind(series) == "日期型":
            result = dp.standardize_dates(result, col, date_format)
    return result


def export_split_excel(df, column, out_dir, rules=None):
    """Export each group as an independent Excel file; the worksheet is named after the value."""
    groups = split_by_column(df, column)
    os.makedirs(out_dir, exist_ok=True)
    used_files = set()
    written = []
    for key, sub in groups.items():
        data = apply_export_rules(sub, rules)
        sheet_name = _sanitize(key, 31)
        base = _unique(_sanitize(key, 100), used_files)
        path = os.path.join(out_dir, f"{base}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet_name, index=False)
        written.append(path)
    return written


def export_split_csv(df, column, out_dir, delimiter=",", quote_all=False,
                     encoding="utf-8-sig", rules=None):
    """Export each group as an independent CSV file."""
    groups = split_by_column(df, column)
    os.makedirs(out_dir, exist_ok=True)
    quoting = csv.QUOTE_ALL if quote_all else csv.QUOTE_MINIMAL
    used_files = set()
    written = []
    for key, sub in groups.items():
        data = apply_export_rules(sub, rules)
        base = _unique(_sanitize(key, 100), used_files)
        path = os.path.join(out_dir, f"{base}.csv")
        data.to_csv(path, sep=delimiter, index=False, encoding=encoding, quoting=quoting)
        written.append(path)
    return written
