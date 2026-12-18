"""Dataset splitting and export to Excel and CSV."""
import csv
import os
import re

import pandas as pd

import data_processor as dp

MAX_SHEET_NAME_LENGTH = 31
INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')
QUOTING = {
    "minimal": csv.QUOTE_MINIMAL,
    "all": csv.QUOTE_ALL,
    "none": csv.QUOTE_NONE,
}


def sanitize_sheet_name(name, used_names=()):
    """Turn a field value into a legal, unique Excel worksheet name (max 31 chars)."""
    text = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    base = text[:MAX_SHEET_NAME_LENGTH]
    candidate = base
    existing = {n.lower() for n in used_names}
    idx = 1
    while candidate.lower() in existing:
        suffix = f"_{idx}"
        candidate = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        idx += 1
    return candidate


def sanitize_file_name(name):
    """Make a string usable as a file name."""
    text = INVALID_FILE_CHARS.sub("_", str(name)).strip(" .")
    return text or "data"


def split_by_column(df, column):
    """Split the DataFrame by distinct values of a column. Returns dict label -> DataFrame."""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    groups = {}
    for key, part in df.groupby(column, sort=False, dropna=False):
        label = "空值" if pd.isna(key) else str(key)
        if label in groups:
            n = 2
            while f"{label}_{n}" in groups:
                n += 1
            label = f"{label}_{n}"
        groups[label] = part.reset_index(drop=True)
    return groups


def _file_stem(base_name, label):
    return f"{base_name}_{label}" if base_name else str(label)


def _unique_path(directory, stem, ext, used):
    name = sanitize_file_name(stem)
    candidate = name + ext
    idx = 1
    while candidate.lower() in used or os.path.exists(os.path.join(directory, candidate)):
        candidate = f"{name}_{idx}{ext}"
        idx += 1
    used.add(candidate.lower())
    return os.path.join(directory, candidate)


def export_excel_groups(groups, output_dir, base_name=None, rules=None):
    """Export each group to an independent Excel file; the worksheet is named after the group value."""
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    used_files = set()
    used_sheets = []
    for label, part in groups.items():
        data = dp.apply_format_rules(part, rules) if rules else part
        sheet = sanitize_sheet_name(label, used_sheets)
        used_sheets.append(sheet)
        path = _unique_path(output_dir, _file_stem(base_name, label), ".xlsx", used_files)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(os.path.abspath(path))
    return paths


def export_csv_groups(groups, output_dir, base_name=None, rules=None,
                      encoding="utf-8-sig", sep=",", quoting="minimal"):
    """Batch export each group to a CSV file with the given format options."""
    if quoting not in QUOTING:
        raise ValueError("引号模式仅支持 minimal、all 或 none。")
    if len(sep) != 1:
        raise ValueError("CSV 分隔符必须为单个字符。")
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    used = set()
    for label, part in groups.items():
        data = dp.apply_format_rules(part, rules) if rules else part
        path = _unique_path(output_dir, _file_stem(base_name, label), ".csv", used)
        data.to_csv(
            path,
            index=False,
            sep=sep,
            encoding=encoding,
            quoting=QUOTING[quoting],
            escapechar="\\" if quoting == "none" else None,
        )
        paths.append(os.path.abspath(path))
    return paths
