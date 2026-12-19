"""Data splitting and export to Excel / CSV, with optional formatting rules."""

import codecs
import os
import re

import pandas as pd

import data_processor as dp

FILE_ILLEGAL = re.compile(r'[\\/:*?"<>|\r\n\t]')
SHEET_ILLEGAL = re.compile(r"[\[\]:*?/\\]")
SHEET_MAX_LEN = 31


def validate_encoding(encoding):
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"无效的编码名称：{encoding}") from exc
    return encoding


def sanitize_sheet_name(value, used=None, max_len=SHEET_MAX_LEN):
    """Convert a value into a legal Excel worksheet name (<=31 chars, no []:*?/\\)."""
    name = SHEET_ILLEGAL.sub("_", str(value)).strip().strip("'")
    name = (name or "Sheet")[:max_len]
    used_lower = {n.lower() for n in (used or [])}
    candidate, idx = name, 2
    while candidate.lower() in used_lower:
        suffix = f"_{idx}"
        candidate = name[:max_len - len(suffix)] + suffix
        idx += 1
    return candidate


def sanitize_file_name(value):
    name = FILE_ILLEGAL.sub("_", str(value)).strip().rstrip(".")
    return name[:100] or "未命名"


def _unique_file_name(base, ext, used):
    candidate = f"{base}{ext}"
    idx = 2
    while candidate.lower() in used:
        candidate = f"{base}_{idx}{ext}"
        idx += 1
    used.add(candidate.lower())
    return candidate


def split_by_column(df, column):
    """Split the dataset by the values of a categorical field. Returns dict: key -> DataFrame."""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    groups = {}
    for value, sub in df.groupby(column, dropna=False, sort=False):
        key = "缺失值" if pd.isna(value) else str(value)
        base, idx = key, 2
        while key in groups:
            key = f"{base}_{idx}"
            idx += 1
        groups[key] = sub.copy()
    return groups


def _prepare(data, rules):
    return dp.apply_format_rules(data, rules) if rules else data


def export_split_excel(groups, out_dir, rules=None):
    """Write each group to an independent Excel file; the worksheet name is a legal form of the value."""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    used_files = set()
    for key, sub in groups.items():
        data = _prepare(sub, rules)
        sheet = sanitize_sheet_name(key)
        fname = _unique_file_name(sanitize_file_name(key), ".xlsx", used_files)
        path = os.path.join(out_dir, fname)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_split_csv(groups, out_dir, rules=None, sep=",", encoding="utf-8-sig"):
    """Batch export each group to a CSV file."""
    validate_encoding(encoding)
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    used_files = set()
    for key, sub in groups.items():
        data = _prepare(sub, rules)
        fname = _unique_file_name(sanitize_file_name(key), ".csv", used_files)
        path = os.path.join(out_dir, fname)
        data.to_csv(path, index=False, sep=sep, encoding=encoding)
        paths.append(path)
    return paths


def export_dataframe(df, path, rules=None, sep=",", encoding="utf-8-sig"):
    """Export a single DataFrame to .xlsx or .csv. Returns the written path."""
    ext = os.path.splitext(path)[1].lower()
    data = _prepare(df, rules)
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    if ext == ".csv":
        validate_encoding(encoding)
        data.to_csv(path, index=False, sep=sep, encoding=encoding)
    elif ext == ".xlsx":
        sheet = sanitize_sheet_name(os.path.splitext(os.path.basename(path))[0])
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
    else:
        raise ValueError("仅支持导出为 .xlsx 或 .csv 文件。")
    return path
