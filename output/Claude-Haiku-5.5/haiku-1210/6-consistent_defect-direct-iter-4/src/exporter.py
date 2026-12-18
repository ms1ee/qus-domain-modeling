"""Data splitting and export: sheet name validation, multi-sheet Excel and batch CSV output."""

import os
import re

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
RESERVED_SHEET_NAMES = {"history"}
EMPTY_LABEL = "空值"
_INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')


def _ensure_parent_dir(path):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)


def split_by_column(df, column):
    """Split df by the values of column. Returns dict: value text -> sub DataFrame."""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if df.empty:
        raise ValueError("数据为空，无法拆分。")
    keys = df[column].map(lambda v: EMPTY_LABEL if pd.isna(v) else str(v))
    parts = {}
    for key, group in df.groupby(keys, sort=False):
        parts[str(key)] = group.reset_index(drop=True)
    return parts


def sanitize_sheet_name(name, used_names):
    """Turn a field value into a legal, unique Excel worksheet name.

    Illegal characters (\\ / ? * [ ] :) are replaced by '_', the name is limited
    to 31 characters, and a numeric suffix is added to avoid duplicates.
    """
    base = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'").strip()
    if not base:
        base = EMPTY_LABEL
    base = base[:MAX_SHEET_NAME_LENGTH]
    taken = {n.lower() for n in used_names} | RESERVED_SHEET_NAMES
    candidate = base
    index = 1
    while candidate.lower() in taken:
        suffix = f"_{index}"
        candidate = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def _safe_file_name(name, used_names):
    base = _INVALID_FILE_CHARS.sub("_", str(name)).strip()
    if not base:
        base = EMPTY_LABEL
    candidate = base
    index = 1
    taken = {n.lower() for n in used_names}
    while candidate.lower() in taken:
        candidate = f"{base}_{index}"
        index += 1
    return candidate


def export_split_excel(parts, path, formatter=None):
    """Write each part to its own worksheet of one Excel file.

    formatter: optional callable applied to each part before writing.
    Returns a list of (original value, worksheet name) tuples.
    """
    if not parts:
        raise ValueError("没有可导出的拆分数据。")
    if not path.lower().endswith(".xlsx"):
        path = path + ".xlsx"
    _ensure_parent_dir(path)
    mapping = []
    used = []
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for original, data in parts.items():
            sheet = sanitize_sheet_name(original, used)
            used.append(sheet)
            output = formatter(data) if formatter else data
            output.to_excel(writer, sheet_name=sheet, index=False)
            mapping.append((original, sheet))
    return mapping


def export_split_csv(parts, directory, delimiter=",", encoding="utf-8-sig", formatter=None):
    """Write each part to its own CSV file in directory. Returns the list of file paths."""
    if not parts:
        raise ValueError("没有可导出的拆分数据。")
    os.makedirs(directory, exist_ok=True)
    paths = []
    used = []
    for original, data in parts.items():
        file_stem = _safe_file_name(original, used)
        used.append(file_stem)
        output = formatter(data) if formatter else data
        file_path = os.path.join(directory, f"{file_stem}.csv")
        output.to_csv(file_path, sep=delimiter, encoding=encoding, index=False)
        paths.append(file_path)
    return paths


def export_excel(df, path, formatter=None):
    """Export a single DataFrame to one Excel file. Returns the written path."""
    if not path.lower().endswith(".xlsx"):
        path = path + ".xlsx"
    _ensure_parent_dir(path)
    output = formatter(df) if formatter else df
    output.to_excel(path, index=False, engine="openpyxl")
    return path
