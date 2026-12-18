"""Dataset splitting and export to Excel / CSV."""
import os
import re

import pandas as pd

from data_processor import apply_formatting_rules

INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]+')
MAX_SHEET_NAME_LENGTH = 31


def sanitize_sheet_name(name, used=()):
    """Convert a value into a legal, unique Excel worksheet name."""
    base = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'").strip()
    if not base:
        base = "Sheet"
    base = base[:MAX_SHEET_NAME_LENGTH]
    used_lower = {u.lower() for u in used}
    candidate = base
    index = 1
    while candidate.lower() in used_lower:
        suffix = f"_{index}"
        candidate = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def sanitize_file_name(name):
    """Convert a value into a legal file name stem."""
    text = INVALID_FILE_CHARS.sub("_", str(name)).strip()
    return text or "unnamed"


def split_by_field(df, field):
    """Split a DataFrame by the distinct values of a categorical field."""
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    groups = {}
    for value, part in df.groupby(field, sort=False, dropna=True):
        groups[str(value)] = part.reset_index(drop=True)
    if not groups:
        raise ValueError("字段没有有效取值，无法拆分。")
    return groups


def _ensure_dir(path):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def export_split_excel(groups, path, rules=None):
    """Write each group to its own worksheet. Returns {original value: sheet name}."""
    if not groups:
        raise ValueError("没有可导出的数据。")
    _ensure_dir(path)
    used = []
    mapping = {}
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for value, part in groups.items():
            out = apply_formatting_rules(part, rules) if rules else part
            sheet = sanitize_sheet_name(value, used)
            used.append(sheet)
            mapping[value] = sheet
            out.to_excel(writer, sheet_name=sheet, index=False)
    return mapping


def export_split_csv(groups, out_dir, sep=",", encoding="utf-8-sig", rules=None):
    """Write each group to its own CSV file. Returns the list of written paths."""
    if not groups:
        raise ValueError("没有可导出的数据。")
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    used = set()
    for value, part in groups.items():
        out = apply_formatting_rules(part, rules) if rules else part
        stem = sanitize_file_name(value)
        name = stem
        index = 1
        while name.lower() in used:
            name = f"{stem}_{index}"
            index += 1
        used.add(name.lower())
        path = os.path.join(out_dir, f"{name}.csv")
        out.to_csv(path, index=False, sep=sep, encoding=encoding)
        paths.append(path)
    return paths


def export_dataframe(df, path, fmt="xlsx", sep=",", encoding="utf-8-sig"):
    """Export a single DataFrame as xlsx or csv."""
    if fmt not in ("xlsx", "csv"):
        raise ValueError("导出格式仅支持 xlsx 或 csv。")
    _ensure_dir(path)
    if fmt == "xlsx":
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        df.to_excel(path, index=False, engine="openpyxl")
    else:
        if not path.lower().endswith(".csv"):
            path += ".csv"
        df.to_csv(path, index=False, sep=sep, encoding=encoding)
    return path
