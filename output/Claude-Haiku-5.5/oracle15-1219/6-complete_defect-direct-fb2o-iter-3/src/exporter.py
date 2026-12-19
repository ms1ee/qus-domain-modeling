"""Data splitting by category and Excel export."""
import os
import re

import pandas as pd

try:
    from .data_processor import apply_format_rules
except ImportError:
    from data_processor import apply_format_rules

EMPTY_KEY_LABEL = "空值"
MAX_SHEET_NAME_LENGTH = 31
_SHEET_INVALID = re.compile(r"[\[\]:*?/\\]")
_FILE_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def check_sheet_name(raw_name):
    """Return a list of Chinese issue descriptions for a candidate worksheet name."""
    text = str(raw_name)
    issues = []
    if not text.strip():
        issues.append("名称为空")
    if _SHEET_INVALID.search(text):
        issues.append("包含非法字符 [ ] : * ? / \\")
    if len(text) > MAX_SHEET_NAME_LENGTH:
        issues.append(f"长度超过 {MAX_SHEET_NAME_LENGTH} 个字符")
    if text.startswith("'") or text.endswith("'"):
        issues.append("不能以单引号开头或结尾")
    return issues


def normalize_sheet_name(raw_name, used_names=()):
    """Convert a value into a legal, unique worksheet name."""
    name = _SHEET_INVALID.sub("_", str(raw_name)).strip().strip("'")
    if not name:
        name = "Sheet"
    name = name[:MAX_SHEET_NAME_LENGTH]
    used = {n.lower() for n in used_names}
    candidate = name
    counter = 1
    while candidate.lower() in used:
        suffix = f"_{counter}"
        candidate = name[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        counter += 1
    return candidate


def sanitize_filename(raw):
    name = _FILE_INVALID.sub("_", str(raw)).strip().strip(".")
    return name[:100] or "data"


def _group_key(value):
    if pd.isna(value):
        return EMPTY_KEY_LABEL
    text = str(value).strip()
    return text if text else EMPTY_KEY_LABEL


def split_by_column(df, column):
    """Split the DataFrame into a dict {value: sub-DataFrame} by a categorical field."""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    keys = df[column].map(_group_key)
    groups = {}
    for key in keys.unique():
        groups[key] = df[keys == key].copy()
    return groups


def export_split_excel(df, column, output_dir, file_prefix="", rules=None):
    """Split by `column` and write one independent Excel file per value.

    Each file contains a single worksheet named after the (legalised) value.
    Returns a list of dicts: key, file, sheet, rows, renamed.
    """
    working = apply_format_rules(df, rules) if rules else df
    groups = split_by_column(working, column)
    os.makedirs(output_dir, exist_ok=True)
    results = []
    used_files = set()
    for key, part in groups.items():
        sheet = normalize_sheet_name(key)
        base = sanitize_filename(f"{file_prefix}{key}")
        filename = base + ".xlsx"
        counter = 1
        while filename.lower() in used_files:
            filename = f"{base}_{counter}.xlsx"
            counter += 1
        used_files.add(filename.lower())
        path = os.path.join(output_dir, filename)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            part.to_excel(writer, sheet_name=sheet, index=False)
        results.append({
            "key": key,
            "file": path,
            "sheet": sheet,
            "rows": len(part),
            "renamed": sheet != key,
        })
    return results


def export_dataframe(df, path, rules=None):
    """Export a DataFrame to a single Excel file, optionally applying format rules."""
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    working = apply_format_rules(df, rules) if rules else df
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        working.to_excel(writer, sheet_name="数据", index=False)
    return path
