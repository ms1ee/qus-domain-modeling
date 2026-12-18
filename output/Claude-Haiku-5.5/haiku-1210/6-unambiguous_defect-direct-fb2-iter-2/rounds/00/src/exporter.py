"""Data splitting and export: sheet/file name sanitising, Excel and CSV batch export."""

import os
import re

import pandas as pd

from data_processor import apply_format_rules

INVALID_SHEET_CHARS = re.compile(r"[\\/?*\[\]:]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\r\n]')
MAX_SHEET_NAME_LENGTH = 31


def sanitize_sheet_name(name, used=None):
    """Make a legal Excel worksheet name; ensures uniqueness when `used` (lowercase set) is given."""
    text = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    text = (text.strip() or "Sheet")[:MAX_SHEET_NAME_LENGTH]
    if used is None:
        return text
    candidate = text
    index = 1
    while candidate.lower() in used:
        index += 1
        suffix = f"_{index}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
    used.add(candidate.lower())
    return candidate


def sanitize_filename(name, used=None):
    """Make a legal file name; ensures uniqueness when `used` (lowercase set) is given."""
    text = INVALID_FILE_CHARS.sub("_", str(name)).strip(" .")[:100] or "数据"
    if used is None:
        return text
    candidate = text
    index = 1
    while candidate.lower() in used:
        index += 1
        candidate = f"{text}_{index}"
    used.add(candidate.lower())
    return candidate


def split_by_column(df, column):
    """Split the DataFrame by distinct values of a categorical field."""
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在。")
    keys = df[column].map(lambda v: "缺失值" if pd.isna(v) else str(v))
    groups = {}
    for key, part in df.groupby(keys, sort=False):
        groups[str(key)] = part.reset_index(drop=True)
    return groups


def _prepare(df, rules):
    return apply_format_rules(df, rules) if rules else df


def export_excel(groups, out_dir, mode="per_file", base_name="拆分结果", rules=None):
    """Export groups to Excel.

    mode 'per_file': one independent .xlsx file per group.
    mode 'single_workbook': all groups as separate worksheets in one workbook.
    Returns list of written file paths.
    """
    os.makedirs(out_dir, exist_ok=True)
    written = []
    if mode == "single_workbook":
        path = os.path.join(out_dir, sanitize_filename(base_name) + ".xlsx")
        used = set()
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for key, df in groups.items():
                sheet = sanitize_sheet_name(key, used)
                _prepare(df, rules).to_excel(writer, sheet_name=sheet, index=False)
        written.append(path)
        return written

    used_files = set()
    for key, df in groups.items():
        file_name = sanitize_filename(key, used_files) + ".xlsx"
        path = os.path.join(out_dir, file_name)
        _prepare(df, rules).to_excel(path, sheet_name=sanitize_sheet_name(key), index=False)
        written.append(path)
    return written


def export_csv_batch(groups, out_dir, rules=None, encoding="utf-8-sig", sep=","):
    """Export each group to its own CSV file; returns list of written file paths."""
    os.makedirs(out_dir, exist_ok=True)
    written = []
    used_files = set()
    for key, df in groups.items():
        file_name = sanitize_filename(key, used_files) + ".csv"
        path = os.path.join(out_dir, file_name)
        _prepare(df, rules).to_csv(path, index=False, encoding=encoding, sep=sep)
        written.append(path)
    return written
