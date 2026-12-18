"""Data splitting and export: multi-sheet Excel and batch CSV."""
import codecs
import os
import re

import pandas as pd

from src.data_processor import apply_format_rules

INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')
RESERVED_SHEET_NAMES = {"history"}
MAX_SHEET_LEN = 31


def split_by_column(df, column):
    """Split the data by the distinct values of a categorical field."""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    keys = df[column]
    groups = {}
    values = keys.dropna().unique()
    for value in sorted(values, key=lambda x: str(x)):
        groups[str(value)] = df[keys == value].reset_index(drop=True)
    if keys.isna().any():
        groups["缺失值"] = df[keys.isna()].reset_index(drop=True)
    if not groups:
        raise ValueError("该字段没有可用于拆分的取值")
    return groups


def sanitize_sheet_name(name, used):
    """Return a legal, unique Excel worksheet name and register it in ``used``."""
    base = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not base:
        base = "Sheet"
    if base.lower() in RESERVED_SHEET_NAMES:
        base = f"{base}_sheet"
    base = base[:MAX_SHEET_LEN]
    candidate = base
    index = 1
    while candidate.lower() in {u.lower() for u in used}:
        suffix = f"_{index}"
        candidate = base[:MAX_SHEET_LEN - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def _unique_file_stem(name, used):
    base = INVALID_FILE_CHARS.sub("_", str(name)).strip() or "data"
    candidate = base
    index = 1
    while candidate.lower() in {u.lower() for u in used}:
        candidate = f"{base}_{index}"
        index += 1
    used.add(candidate)
    return candidate


def export_split_excel(groups, path, rules=None):
    """Write each group to its own worksheet. Returns [(original_key, sheet_name)]."""
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    used = set()
    mapping = []
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for key, df in groups.items():
            output = apply_format_rules(df, rules) if rules else df
            sheet = sanitize_sheet_name(key, used)
            output.to_excel(writer, sheet_name=sheet, index=False)
            mapping.append((key, sheet))
    return mapping


def export_csv_batch(groups, out_dir, delimiter=",", encoding="utf-8-sig",
                     rules=None, prefix=""):
    """Export each group to a separate CSV file. Returns the list of file paths."""
    if not delimiter or "\n" in delimiter or "\r" in delimiter:
        raise ValueError("CSV 分隔符不能为空或包含换行符")
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    os.makedirs(out_dir, exist_ok=True)
    used = set()
    files = []
    for key, df in groups.items():
        output = apply_format_rules(df, rules) if rules else df
        stem = _unique_file_stem(f"{prefix}{key}", used)
        path = os.path.join(out_dir, f"{stem}.csv")
        output.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        files.append(path)
    return files
