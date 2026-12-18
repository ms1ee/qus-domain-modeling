"""Data splitting by categorical values and export to Excel / CSV."""
import os
import re

import pandas as pd

_SHEET_INVALID = re.compile(r"[\\/*?:\[\]]")
_FILE_INVALID = re.compile(r'[\\/:*?"<>|\[\]\r\n\t]')
MAX_SHEET_NAME_LENGTH = 31


def sanitize_sheet_name(name, used=None):
    """Convert a value into a legal Excel worksheet name (<=31 chars, no []:*?/\\), unique if used is given."""
    text = _SHEET_INVALID.sub("_", str(name)).strip().strip("'")
    text = text[:MAX_SHEET_NAME_LENGTH] or "Sheet"
    if used is None:
        return text
    candidate = text
    counter = 1
    lowered = {u.lower() for u in used}
    while candidate.lower() in lowered:
        suffix = f"_{counter}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        counter += 1
    used.add(candidate)
    return candidate


def sanitize_filename(name, default="output"):
    """Convert a value into a legal file name."""
    text = _FILE_INVALID.sub("_", str(name)).strip(" .")[:100]
    return text or default


def _unique_filename(name, used):
    candidate = name
    counter = 1
    while candidate.lower() in used:
        candidate = f"{name}_{counter}"
        counter += 1
    used.add(candidate.lower())
    return candidate


def split_by_column(df, column):
    """Split the DataFrame by the values of a categorical field; returns {value_text: DataFrame}."""
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")
    keys = df[column].map(lambda v: "缺失值" if pd.isna(v) else str(v))
    groups = {}
    for key, sub in df.groupby(keys, sort=False):
        groups[str(key)] = sub.copy()
    return groups


def export_excel(df, path, sheet_name="Sheet1"):
    """Export a DataFrame to an .xlsx file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sanitize_sheet_name(sheet_name), index=False)
    return path


def export_split_workbook(groups, path):
    """Export all groups into one workbook; each group becomes a worksheet named by its value."""
    if not groups:
        raise ValueError("没有可导出的分组数据。")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    used = set()
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for key, sub in groups.items():
            sub.to_excel(writer, sheet_name=sanitize_sheet_name(key, used), index=False)
    return path


def export_split_separate(groups, out_dir):
    """Export each group as an independent Excel file named by its value."""
    if not groups:
        raise ValueError("没有可导出的分组数据。")
    os.makedirs(out_dir, exist_ok=True)
    used = set()
    paths = []
    for key, sub in groups.items():
        fname = _unique_filename(sanitize_filename(key), used)
        path = os.path.join(out_dir, fname + ".xlsx")
        export_excel(sub, path, sheet_name=key)
        paths.append(path)
    return paths


def export_csv_batch(groups, out_dir, encoding="utf-8-sig", sep=","):
    """Batch export groups to CSV files named by their values."""
    if not groups:
        raise ValueError("没有可导出的分组数据。")
    os.makedirs(out_dir, exist_ok=True)
    used = set()
    paths = []
    for key, sub in groups.items():
        fname = _unique_filename(sanitize_filename(key), used)
        path = os.path.join(out_dir, fname + ".csv")
        sub.to_csv(path, index=False, sep=sep, encoding=encoding)
        paths.append(path)
    return paths
