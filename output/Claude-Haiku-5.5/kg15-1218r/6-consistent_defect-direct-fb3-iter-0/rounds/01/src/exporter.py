"""Data splitting and export: Excel split files, CSV batch export."""

import os
import re

import pandas as pd

INVALID_SHEET_CHARS = re.compile(r"[\[\]:\*\?/\\]")
INVALID_FILE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
MAX_SHEET_NAME_LENGTH = 31
MISSING_LABEL = "缺失值"


def is_legal_sheet_name(name):
    """Check Excel worksheet name rules: non-empty, <=31 chars, no []:*?/\\ and no leading/trailing apostrophe."""
    return (
        bool(name)
        and len(name) <= MAX_SHEET_NAME_LENGTH
        and INVALID_SHEET_CHARS.search(name) is None
        and not name.startswith("'")
        and not name.endswith("'")
    )


def sanitize_sheet_name(value):
    """Convert a field value into a legal Excel worksheet name."""
    text = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not text:
        text = "Sheet"
    return text[:MAX_SHEET_NAME_LENGTH]


def sanitize_file_name(value):
    """Convert text into a safe file name."""
    text = INVALID_FILE_CHARS.sub("_", str(value)).strip().strip(".")
    if not text:
        text = "file"
    return text[:100]


def _unique_name(base, used):
    name = base
    counter = 1
    while name.lower() in used:
        name = f"{base}_{counter}"
        counter += 1
    used.add(name.lower())
    return name


def split_by_column(df, column):
    """Split df by the values of a field; returns dict value_text -> DataFrame."""
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")
    keys = df[column].where(df[column].notna(), MISSING_LABEL).astype(str)
    return {key: df[keys == key].copy() for key in keys.unique()}


def export_excel(df, path, sheet_name="Sheet1"):
    """Write a single DataFrame to an Excel file."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sheet_name, index=False)
    return path


def export_split_excel(df, column, out_dir):
    """
    Split df by the values of column and write one independent Excel file per value.
    Each file's worksheet is named after the field value (sanitized to a legal sheet name).
    Returns a list of tuples (file_path, sheet_name, original_value).
    """
    os.makedirs(out_dir, exist_ok=True)
    used_files = set()
    results = []
    for value, subset in split_by_column(df, column).items():
        sheet_name = sanitize_sheet_name(value)
        file_name = _unique_name(sanitize_file_name(value), used_files)
        path = os.path.join(out_dir, f"{file_name}.xlsx")
        export_excel(subset, path, sheet_name=sheet_name)
        results.append((path, sheet_name, value))
    return results


def export_csv_files(frames, out_dir, delimiter=",", encoding="utf-8-sig"):
    """
    Batch export DataFrames to CSV files.
    frames: dict name -> DataFrame. Returns list of written file paths.
    """
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    os.makedirs(out_dir, exist_ok=True)
    used = set()
    paths = []
    for name, df in frames.items():
        file_name = _unique_name(sanitize_file_name(name), used)
        path = os.path.join(out_dir, f"{file_name}.csv")
        df.to_csv(path, sep=delimiter, encoding=encoding, index=False)
        paths.append(path)
    return paths
