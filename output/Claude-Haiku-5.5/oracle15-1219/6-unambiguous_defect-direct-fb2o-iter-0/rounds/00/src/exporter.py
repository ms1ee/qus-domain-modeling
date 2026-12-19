"""Dataset splitting and export to Excel and CSV."""
import os
import re

import pandas as pd

_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')
MAX_SHEET_LEN = 31
_RESERVED_SHEET_NAMES = {"history"}


def make_sheet_name(raw, used):
    """Convert any value to a legal, unique Excel worksheet name (added to `used`)."""
    name = _INVALID_SHEET_CHARS.sub("_", str(raw)).strip().strip("'")
    if not name:
        name = "Sheet"
    if name.lower() in _RESERVED_SHEET_NAMES:
        name += "_"
    name = name[:MAX_SHEET_LEN]
    base = name
    index = 1
    while name.lower() in used:
        suffix = f"_{index}"
        name = base[:MAX_SHEET_LEN - len(suffix)] + suffix
        index += 1
    used.add(name.lower())
    return name


def split_by_column(df, column):
    """Split the dataset by the distinct values of a categorical column.

    Returns {legal_sheet_name: sub_DataFrame}.
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    groups = {}
    used = set()
    for value, sub in df.groupby(column, sort=False, dropna=False):
        label = "空值" if pd.isna(value) else str(value)
        groups[make_sheet_name(label, used)] = sub.reset_index(drop=True)
    return groups


def _ensure_parent_dir(path):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def export_split_excel(groups, path):
    """Write each group to its own worksheet of one Excel file."""
    if not groups:
        raise ValueError("没有可导出的数据。")
    _ensure_parent_dir(path)
    used = set()
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, sub in groups.items():
            sheet = make_sheet_name(name, used)
            sub.to_excel(writer, sheet_name=sheet, index=False)
    return path


def export_dataframe_excel(df, path, sheet_name="Sheet1"):
    """Export a single DataFrame to an Excel file."""
    _ensure_parent_dir(path)
    sheet = make_sheet_name(sheet_name, set())
    df.to_excel(path, sheet_name=sheet, index=False, engine="openpyxl")
    return path


def export_dataframe_csv(df, path, encoding="utf-8-sig", sep=","):
    """Export a single DataFrame to a CSV file."""
    _ensure_parent_dir(path)
    df.to_csv(path, index=False, encoding=encoding, sep=sep)
    return path


def export_split_csv(groups, out_dir, encoding="utf-8-sig", sep=","):
    """Batch export each group to an independent CSV file. Returns the list of file paths."""
    if not groups:
        raise ValueError("没有可导出的数据。")
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    used = set()
    for name, sub in groups.items():
        base = _INVALID_FILE_CHARS.sub("_", str(name)).strip() or "data"
        file_name = base
        index = 1
        while file_name.lower() in used:
            file_name = f"{base}_{index}"
            index += 1
        used.add(file_name.lower())
        path = os.path.join(out_dir, f"{file_name}.csv")
        sub.to_csv(path, index=False, encoding=encoding, sep=sep)
        paths.append(path)
    return paths
