"""Dataset splitting and export to Excel and CSV."""
import os
import re

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
INVALID_SHEET_CHARS = re.compile(r"[\[\]\:\*\?\/\\]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]')


def sanitize_sheet_name(value, used_names=()):
    """Convert a field value into a legal, unique Excel worksheet name."""
    name = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not name:
        name = "Sheet"
    name = name[:MAX_SHEET_NAME_LENGTH]
    taken = {n.lower() for n in used_names}
    candidate = name
    counter = 1
    while candidate.lower() in taken:
        suffix = f"_{counter}"
        candidate = name[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        counter += 1
    return candidate


def sanitize_file_name(value):
    """Convert a value into a legal file name (without extension)."""
    name = INVALID_FILE_CHARS.sub("_", str(value)).strip().strip(".")
    return name or "unnamed"


def split_by_field(df, column):
    """Split the dataset by the distinct values of a field; returns dict value -> DataFrame."""
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")
    groups = {}
    for key, part in df.groupby(column, sort=False, dropna=True):
        groups[str(key)] = part.reset_index(drop=True)
    if not groups:
        raise ValueError("该字段没有有效取值，无法拆分。")
    return groups


def _ensure_dir(path):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def _unique_path(out_dir, base, ext, taken):
    name = base
    counter = 1
    while name.lower() in taken:
        name = f"{base}_{counter}"
        counter += 1
    taken.add(name.lower())
    return os.path.join(out_dir, name + ext)


def export_excel(df, path, sheet_name="Sheet1"):
    """Write a DataFrame to an Excel file with one worksheet."""
    _ensure_dir(path)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sheet_name, index=False)
    return os.path.abspath(path)


def export_csv(df, path, separator=",", encoding="utf-8-sig"):
    """Write a DataFrame to a CSV file."""
    _ensure_dir(path)
    df.to_csv(path, index=False, sep=separator, encoding=encoding)
    return os.path.abspath(path)


def export_split_excel(groups, out_dir):
    """Export each group as an independent Excel file; the sheet name is the legal field value."""
    os.makedirs(out_dir, exist_ok=True)
    results = []
    taken = set()
    for value, part in groups.items():
        path = _unique_path(out_dir, sanitize_file_name(value), ".xlsx", taken)
        sheet = sanitize_sheet_name(value)
        export_excel(part, path, sheet)
        results.append({
            "categoryValue": value,
            "filePath": os.path.abspath(path),
            "format": "xlsx",
            "sheetName": sheet,
        })
    return results


def export_split_csv(groups, out_dir, separator=",", encoding="utf-8-sig"):
    """Batch export each group to a CSV file."""
    os.makedirs(out_dir, exist_ok=True)
    results = []
    taken = set()
    for value, part in groups.items():
        path = _unique_path(out_dir, sanitize_file_name(value), ".csv", taken)
        export_csv(part, path, separator, encoding)
        results.append({
            "categoryValue": value,
            "filePath": os.path.abspath(path),
            "format": "csv",
            "sheetName": "",
        })
    return results
